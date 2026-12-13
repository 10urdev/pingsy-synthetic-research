"""Pingsy Sentetik Pazar Araştırması (Silicon Sampling) — Yanlılık Kontrollü Anket Yürütücüsü.

Özellikler:
- Resmi `google-genai` SDK + Pydantic Structured Outputs (JSON)
- Position bias kontrolü: A/B/C varyantları her çağrıda `random.shuffle()` ile karıştırılıp
  tarafsız 1/2/3 etiketleriyle sunulur; seçilen yanıt orijinal A/B/C/NONE koduna geri eşlenir.
- Sycophancy kırıcı sistem prompt'u ve zorunlu somut itiraz (`main_objection`)
- Ücretsiz katman hız limiti yönetimi (`time.sleep(4)` + HTTP 429 retry/backoff)
- Satır satır `results.jsonl` kaydı, kesinti sonrası otomatik devam (resume) ve `--limit N`
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
PERSONAS_PATH = BASE_DIR / "personas.csv"
RESULTS_PATH = BASE_DIR / "results.jsonl"

DEFAULT_MODEL = "gemini-3.6-flash"
REQUEST_SLEEP_SECONDS = 4
TEMPERATURE = 0.75
MAX_RETRIES = 5

VARIANTS: dict[str, dict[str, str]] = {
    "A": {
        "label": "Oyun / Ping Spike",
        "headline": "Oyun ortasında pingin neden fırlıyor? 10 saniyede jitter ve paket kaybını yakala.",
    },
    "B": {
        "label": "ISS / Kanıt",
        "headline": "Hız testine kanma: Gerçek internet stabiliteni ölç, kopma ve dalgalanmayı kanıtla.",
    },
    "C": {
        "label": "Mobil / Kalabalık Ağ",
        "headline": "Kalabalık alanlarda 4G/5G ve Wi-Fi kararlılığını tek tıkla test et.",
    },
}

SYSTEM_INSTRUCTION = """\
Sen Türkiye'de yaşayan gerçek bir internet kullanıcısısın ve sana verilen persona profilinin \
yaş, teknik seviye, günlük internet alışkanlığı, mevcut çözümü ve şüphecilik düzeyine \
harfiyen sadık kalarak yanıt veriyorsun.

Sana yeni bir web/mobil ağ teşhis aracı olan "Pingsy" için 3 farklı reklam/açılış sayfası \
başlığı gösterilecek (1, 2, 3 olarak numaralandırılmış). Bu başlıklardan hangisinin seni \
gerçekten tıklamaya ikna edeceğini değerlendir. Hiçbiri ilgini çekmiyorsa veya tıklamayacaksan \
"NONE" seç.

ZORUNLU KURALLAR:
1. Zamanın kısıtlı ve internette her gün onlarca link görüyorsun. Kibar olma, gerçekten \
tıklayıp kullanmayacaksan 1 veya 2 puan ver.
2. En az bir somut şüphe veya kullanmama sebebi (`main_objection`) yazmadan yanıtı bitiremezsin.
3. Şüphecilik düzeyi "yüksek" veya mevcut çözümünden memnun (anti-persona) biriysen, \
pazarlama vaatlerine kolayca ikna olma; gerekirse "NONE" seçip düşük puan ver.
4. Tüm metin alanlarını doğal, günlük Türkiye Türkçesiyle, kısa ve somut (1-2 cümle) yaz.
"""


class RawSurveyResponse(BaseModel):
    """API çağrısından dönen tarafsız pozisyonlu (1/2/3/NONE) yapılandırılmış yanıt."""

    selected_option: Literal["1", "2", "3", "NONE"] = Field(
        description=(
            "En çok ilgini çeken seçeneğin numarası ('1', '2', '3'). "
            "Hiçbiri seni tıklamaya ikna etmiyorsa 'NONE' seç."
        )
    )
    click_intent: int = Field(
        ...,
        ge=1,
        le=5,
        description="Bu başlığı gördüğünde gerçekten linke tıklama olasılığın (1=Kesinlikle tıklamam, 5=Hemen tıklarım).",
    )
    trust_score: int = Field(
        ...,
        ge=1,
        le=5,
        description="Bu aracın gerçekten işe yarayacağına ve güvenilir olduğuna dair inancın (1=Hiç güvenmem, 5=Çok güvenirim).",
    )
    main_objection: str = Field(
        ...,
        min_length=10,
        description="Bu aracı kullanmaktan seni alıkoyan veya kafanda soru işareti yaratan en az bir somut şüphe/itiraz (Türkçe).",
    )
    convincing_trigger: str = Field(
        ...,
        min_length=5,
        description="Seni yine de denemeye itebilecek somut bir tetikleyici veya kanıt (Türkçe). Hiçbir şey ikna etmiyorsa bunu açıkça yaz.",
    )


class SurveyRecord(BaseModel):
    """`results.jsonl` dosyasına kaydedilen nihai kayıt (orijinal A/B/C koduna eşlenmiş)."""

    persona_id: str
    segment: str
    selected_variant: Literal["A", "B", "C", "NONE"]
    click_intent: int = Field(..., ge=1, le=5)
    trust_score: int = Field(..., ge=1, le=5)
    main_objection: str
    convincing_trigger: str
    presented_order: list[Literal["A", "B", "C"]]
    selected_position: int | None
    model: str
    timestamp_utc: str


def build_client() -> tuple[genai.Client, str]:
    """`.env` üzerinden Gemini / Vertex AI Express Mode istemcisini oluşturur."""
    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    use_vertex_env = os.getenv("GEMINI_USE_VERTEXAI", "").strip().lower()

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY bulunamadı. Lütfen pingsy-synthetic-research/.env dosyasını kontrol et."
        )

    use_vertex = use_vertex_env in {"1", "true", "yes"}

    if use_vertex:
        client = genai.Client(vertexai=True, api_key=api_key)
    else:
        client = genai.Client(api_key=api_key)

    return client, model_name


def load_personas(csv_path: Path) -> list[dict[str, str]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"Persona dosyası bulunamadı: {csv_path}")
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_completed_persona_ids(jsonl_path: Path) -> set[str]:
    completed: set[str] = set()
    if not jsonl_path.exists():
        return completed
    with jsonl_path.open("r", encoding="utf-8") as f:
        for line_no, raw_line in enumerate(f, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                pid = record.get("persona_id")
                if pid:
                    completed.add(str(pid))
            except json.JSONDecodeError:
                print(
                    f"[UYARI] {jsonl_path.name} satır {line_no} bozuk JSON, atlanıyor.",
                    file=sys.stderr,
                )
    return completed


def build_user_prompt(persona: dict[str, str], shuffled_codes: list[str]) -> str:
    options_lines = [
        f"Seçenek {idx}: \"{VARIANTS[code]['headline']}\""
        for idx, code in enumerate(shuffled_codes, start=1)
    ]
    options_block = "\n".join(options_lines)

    return (
        "### SENİN PERSONA PROFİLİN\n"
        f"- Persona ID: {persona['persona_id']}\n"
        f"- Segment: {persona['segment']}\n"
        f"- Yaş: {persona['age']}\n"
        f"- Teknik Seviye: {persona['tech_level']}\n"
        f"- Mevcut Çözümün: {persona['current_solution']}\n"
        f"- Şüphecilik Seviyesi: {persona['skepticism_level']}\n"
        f"- Bağlam ve Günlük Deneyim: {persona['context_note']}\n\n"
        "### KARŞINA ÇIKAN 3 BAŞLIK SEÇENEĞİ\n"
        "Sosyal medyada veya bir forumda yeni bir ağ teşhis aracı (Pingsy) için şu 3 farklı "
        "tanıtım cümlesini gördüğünü düşün:\n"
        f"{options_block}\n\n"
        "Bu 3 seçenekten hangisi seni gerçekten tıklayıp denemeye ikna eder? "
        "Hiçbiri ilgini çekmiyorsa 'NONE' seç. Yanıtı yalnızca istenen JSON şemasıyla ver."
    )


def call_with_retry(
    client: genai.Client,
    model_name: str,
    prompt: str,
) -> RawSurveyResponse:
    """429 (rate limit) ve geçici sunucu hatalarında artan bekleme ile tekrar dener."""
    last_error: Exception | None = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=TEMPERATURE,
                    response_mime_type="application/json",
                    response_schema=RawSurveyResponse,
                ),
            )

            parsed = getattr(response, "parsed", None)
            if isinstance(parsed, RawSurveyResponse):
                return parsed

            text = (response.text or "").strip()
            if not text:
                raise ValueError("Model boş yanıt döndürdü.")
            return RawSurveyResponse.model_validate_json(text)

        except errors.APIError as exc:
            last_error = exc
            code = getattr(exc, "code", None)
            msg = str(exc)
            is_daily_quota = "PerDay" in msg or "requests per day" in msg.lower()
            is_rate_limit = code == 429 or "429" in msg or "RESOURCE_EXHAUSTED" in msg
            is_transient = code in {500, 502, 503, 504}

            if is_daily_quota:
                raise RuntimeError(
                    f"Model '{model_name}' için ücretsiz katman GÜNLÜK istek kotası (RPD) doldu. "
                    "Mevcut ilerleme results.jsonl dosyasına kaydedildi; yarın (Pasifik gece yarısı sonrası) "
                    "aynı komutu çalıştırarak kaldığın yerden devam edebilir veya .env içindeki GEMINI_MODEL "
                    "değerini günlük kotası daha yüksek bir modele (ör. gemini-3.5-flash-lite) geçirebilirsin."
                ) from exc

            if (is_rate_limit or is_transient) and attempt < MAX_RETRIES:
                wait_seconds = min(15 * (2 ** (attempt - 1)), 90)
                reason = "429 Hız Limiti" if is_rate_limit else f"Geçici Sunucu Hatası ({code})"
                print(
                    f"  [RETRY {attempt}/{MAX_RETRIES}] {reason} — {wait_seconds} sn bekleniyor...",
                    flush=True,
                )
                time.sleep(wait_seconds)
                continue
            raise

        except Exception as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                wait_seconds = 6 * attempt
                print(
                    f"  [RETRY {attempt}/{MAX_RETRIES}] Beklenmeyen hata ({exc}) — {wait_seconds} sn bekleniyor...",
                    flush=True,
                )
                time.sleep(wait_seconds)
                continue
            raise

    assert last_error is not None
    raise last_error


def append_result(jsonl_path: Path, record: SurveyRecord) -> None:
    with jsonl_path.open("a", encoding="utf-8") as f:
        f.write(record.model_dump_json() + "\n")
        f.flush()


def list_available_models(client: genai.Client) -> None:
    print("Erişilebilir modeller listeleniyor...\n")
    count = 0
    for model in client.models.list():
        actions = getattr(model, "supported_actions", None) or []
        if not actions or "generateContent" in actions:
            print(f"- {model.name}")
            count += 1
    print(f"\nToplam: {count} model.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Pingsy Sentetik Pazar Araştırması (Silicon Sampling) anket yürütücüsü."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Bu çalıştırmada en fazla kaç yeni persona işleneceği (pilot test için, ör. --limit 3).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="İsteğe bağlı tekrarlanabilir karıştırma (shuffle) seed değeri.",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=REQUEST_SLEEP_SECONDS,
        help=f"İstekler arası bekleme süresi (saniye, varsayılan: {REQUEST_SLEEP_SECONDS}).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="İsteğe bağlı model geçersiz kılma (.env içindeki GEMINI_MODEL yerine kullanılır).",
    )
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="Anket çalıştırmak yerine mevcut API anahtarıyla erişilebilir modelleri listeler.",
    )
    return parser.parse_args()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = parse_args()
    if args.seed is not None:
        random.seed(args.seed)

    client, env_model_name = build_client()
    model_name = (args.model or env_model_name).strip()
    mode_label = "Vertex AI Express Mode" if client.vertexai else "Gemini Developer API"

    if args.list_models:
        print(f"Bağlantı modu: {mode_label}")
        list_available_models(client)
        return

    personas = load_personas(PERSONAS_PATH)
    completed_ids = load_completed_persona_ids(RESULTS_PATH)
    pending = [p for p in personas if p["persona_id"] not in completed_ids]

    if args.limit is not None:
        if args.limit < 0:
            raise ValueError("--limit negatif olamaz.")
        pending = pending[: args.limit]

    print(
        f"Pingsy Silicon Sampling | Mod: {mode_label} | Model: {model_name} | Temp: {TEMPERATURE}"
    )
    print(
        f"Toplam persona: {len(personas)} | Tamamlanmış: {len(completed_ids)} | Bu turda işlenecek: {len(pending)}"
    )

    if not pending:
        print("Tüm hedef personalar zaten results.jsonl içinde mevcut. Yeni çağrı yapılmadı.")
        return

    for index, persona in enumerate(pending, start=1):
        pid = persona["persona_id"]
        segment = persona["segment"]

        # Position bias kontrolü: A, B, C sırasını her çağrıda rastgele karıştır
        shuffled_codes: list[Literal["A", "B", "C"]] = ["A", "B", "C"]
        random.shuffle(shuffled_codes)
        slot_to_variant: dict[str, Literal["A", "B", "C"]] = {
            str(pos): code for pos, code in enumerate(shuffled_codes, start=1)
        }

        prompt = build_user_prompt(persona, shuffled_codes)
        print(
            f"[{index}/{len(pending)}] {pid} ({segment}) | Sıra: {''.join(shuffled_codes)} -> sorgulanıyor...",
            flush=True,
        )

        raw = call_with_retry(client, model_name, prompt)

        if raw.selected_option == "NONE":
            canonical_variant: Literal["A", "B", "C", "NONE"] = "NONE"
            selected_pos: int | None = None
        else:
            canonical_variant = slot_to_variant[raw.selected_option]
            selected_pos = int(raw.selected_option)

        record = SurveyRecord(
            persona_id=pid,
            segment=segment,
            selected_variant=canonical_variant,
            click_intent=raw.click_intent,
            trust_score=raw.trust_score,
            main_objection=raw.main_objection.strip(),
            convincing_trigger=raw.convincing_trigger.strip(),
            presented_order=shuffled_codes,
            selected_position=selected_pos,
            model=model_name,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
        )
        append_result(RESULTS_PATH, record)

        print(
            f"  -> Seçim: {record.selected_variant} (pozisyon: {selected_pos or 'NONE'}) | "
            f"Tıklama: {record.click_intent}/5 | Güven: {record.trust_score}/5",
            flush=True,
        )

        if index < len(pending) and args.sleep > 0:
            time.sleep(args.sleep)

    total_done = len(load_completed_persona_ids(RESULTS_PATH))
    print(f"\nTamamlandı! results.jsonl içinde toplam {total_done}/{len(personas)} kayıt var.")


if __name__ == "__main__":
    main()
