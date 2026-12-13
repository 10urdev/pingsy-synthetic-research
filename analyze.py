"""Pingsy Sentetik Pazar Araştırması — Analiz, Görselleştirme ve İtiraz Kümeleme Script'i.

İşlevler:
1. `results.jsonl` ile `personas.csv` dosyalarını birleştirir.
2. Terminale varyant dağılımı, varyant bazlı ortalama/standart sapma ve segment kırılımını yazar.
3. `charts/` klasörüne GitHub README için 300 DPI iki grafik kaydeder:
   - `variant_preference.png`
   - `segment_breakdown.png`
4. Tüm `main_objection` metinlerini tek bir Gemini çağrısıyla en sık tekrar eden
   5 ana itiraz temasında gruplayıp `summary_report.md` dosyasına yazar.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
PERSONAS_PATH = BASE_DIR / "personas.csv"
RESULTS_PATH = BASE_DIR / "results.jsonl"
CHARTS_DIR = BASE_DIR / "charts"
REPORT_PATH = BASE_DIR / "summary_report.md"

DEFAULT_MODEL = "gemini-3.6-flash"
VARIANT_ORDER = ["A", "B", "C", "NONE"]
SEGMENT_ORDER = ["yurt_oyuncu", "ev_oyuncu", "mobil_calisan", "anti_persona"]

VARIANT_LABELS = {
    "A": "A: Oyun / Ping Spike",
    "B": "B: ISS / Kanıt",
    "C": "C: Mobil / Kalabalık Ağ",
    "NONE": "NONE: Hiçbiri / Tıklamam",
}

VARIANT_SHORT_LABELS = {
    "A": "A\n(Oyun / Ping)",
    "B": "B\n(ISS / Kanıt)",
    "C": "C\n(Mobil / Ağ)",
    "NONE": "NONE\n(Hiçbiri)",
}

SEGMENT_LABELS = {
    "yurt_oyuncu": "Yurt / Ortak Wi-Fi\nOyuncuları",
    "ev_oyuncu": "Ev İnterneti\nOyuncuları",
    "mobil_calisan": "Mobil / Kalabalık\nAlan Çalışanları",
    "anti_persona": "Şüpheci / İlgisiz\nAnti-Personalar",
}

VARIANT_COLORS = {
    "A": "#2563EB",     # Canlı mavi
    "B": "#0D9488",     # Zümrüt / teal
    "C": "#F59E0B",     # Amber
    "NONE": "#64748B",  # Nötr gri-slate
}


class ObjectionTheme(BaseModel):
    theme_title: str = Field(..., description="Kısa ve net Türkçe itiraz teması başlığı.")
    estimated_count: int = Field(..., ge=1, description="Bu temaya giren tahmini yanıt sayısı.")
    persona_ids: list[str] = Field(..., description="Bu itirazı dile getiren persona_id listesi.")
    summary: str = Field(..., description="Kullanıcıların temel endişesini açıklayan 1-2 cümlelik özet.")
    sample_quote: str = Field(..., description="Ham itirazlardan bu temayı en iyi temsil eden kısa örnek ifade.")
    product_action: str = Field(..., description="Pingsy ürünü veya açılış sayfası için somut aksiyon önerisi.")


class ObjectionSummaryReport(BaseModel):
    executive_takeaway: str = Field(
        ...,
        description="Tüm itirazlara bakıldığında ortaya çıkan 2-3 cümlelik ana yönetici özeti.",
    )
    top_5_themes: list[ObjectionTheme] = Field(
        ...,
        min_length=5,
        max_length=5,
        description="En sık tekrar eden tam 5 ana itiraz teması (sıklığa göre azalan sırada).",
    )


def build_client() -> tuple[genai.Client, str]:
    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    use_vertex_env = os.getenv("GEMINI_USE_VERTEXAI", "").strip().lower()

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY bulunamadı. Lütfen pingsy-synthetic-research/.env dosyasını kontrol et."
        )

    use_vertex = use_vertex_env in {"1", "true", "yes"}

    client = genai.Client(vertexai=True, api_key=api_key) if use_vertex else genai.Client(api_key=api_key)
    return client, model_name


def load_merged_data() -> pd.DataFrame:
    if not PERSONAS_PATH.exists():
        raise FileNotFoundError(f"Persona dosyası bulunamadı: {PERSONAS_PATH}")
    if not RESULTS_PATH.exists():
        raise FileNotFoundError(
            f"Sonuç dosyası bulunamadı: {RESULTS_PATH}\nÖnce `py run_survey.py` komutunu çalıştır."
        )

    personas_df = pd.read_csv(PERSONAS_PATH, encoding="utf-8-sig")

    records: list[dict] = []
    with RESULTS_PATH.open("r", encoding="utf-8") as f:
        for line_no, raw_line in enumerate(f, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                print(f"[UYARI] {RESULTS_PATH.name} satır {line_no} atlandı (bozuk JSON).", file=sys.stderr)

    if not records:
        raise ValueError("results.jsonl içinde analiz edilecek geçerli kayıt bulunamadı.")

    results_df = pd.DataFrame(records)
    # Aynı persona_id birden fazla kez varsa en güncel kaydı tut
    results_df = results_df.drop_duplicates(subset=["persona_id"], keep="last")

    # `segment` sütunu her iki dosyada da bulunduğundan personas.csv'deki kaynağı esas al
    if "segment" in results_df.columns:
        results_df = results_df.drop(columns=["segment"])

    merged = results_df.merge(personas_df, on="persona_id", how="left", validate="one_to_one")
    return merged


def print_terminal_tables(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    total = len(df)
    print("=" * 78)
    print(f"PINGSY SENTETİK PAZAR ARAŞTIRMASI — ANALİZ RAPORU (N = {total})")
    print("=" * 78)

    # 1) Varyant genel seçilme oranları ve NONE oranı
    counts = df["selected_variant"].value_counts().reindex(VARIANT_ORDER, fill_value=0)
    pref_df = pd.DataFrame(
        {
            "Varyant": [VARIANT_LABELS[v] for v in VARIANT_ORDER],
            "Adet": counts.values,
            "Oran (%)": (counts.values / total * 100).round(1),
        },
        index=VARIANT_ORDER,
    )
    print("\n1) VARYANT GENEL SEÇİLME ORANLARI VE 'NONE' ORANI")
    print("-" * 78)
    print(pref_df.to_string(index=False))

    # 2) Varyant bazlı click_intent ve trust_score ortalama + standart sapma
    stats_rows = []
    for variant in VARIANT_ORDER:
        sub = df[df["selected_variant"] == variant]
        n = len(sub)
        if n == 0:
            stats_rows.append(
                {
                    "Varyant": variant,
                    "n": 0,
                    "Click Ort.": "-",
                    "Click Std": "-",
                    "Trust Ort.": "-",
                    "Trust Std": "-",
                }
            )
        else:
            click_std = sub["click_intent"].std(ddof=1) if n > 1 else 0.0
            trust_std = sub["trust_score"].std(ddof=1) if n > 1 else 0.0
            stats_rows.append(
                {
                    "Varyant": variant,
                    "n": n,
                    "Click Ort.": f"{sub['click_intent'].mean():.2f}",
                    "Click Std": f"{click_std:.2f}",
                    "Trust Ort.": f"{sub['trust_score'].mean():.2f}",
                    "Trust Std": f"{trust_std:.2f}",
                }
            )

    # Genel ortalama satırı
    overall_click_std = df["click_intent"].std(ddof=1) if total > 1 else 0.0
    overall_trust_std = df["trust_score"].std(ddof=1) if total > 1 else 0.0
    stats_rows.append(
        {
            "Varyant": "GENEL",
            "n": total,
            "Click Ort.": f"{df['click_intent'].mean():.2f}",
            "Click Std": f"{overall_click_std:.2f}",
            "Trust Ort.": f"{df['trust_score'].mean():.2f}",
            "Trust Std": f"{overall_trust_std:.2f}",
        }
    )
    stats_df = pd.DataFrame(stats_rows)
    print("\n2) VARYANT BAZLI CLICK INTENT VE TRUST SCORE (1-5 ÖLÇEK)")
    print("-" * 78)
    print(stats_df.to_string(index=False))

    # 3) Segment bazlı kırılım tablosu
    seg_order = [s for s in SEGMENT_ORDER if s in set(df["segment"].dropna())]
    for s in df["segment"].dropna().unique():
        if s not in seg_order:
            seg_order.append(s)

    seg_ct = pd.crosstab(df["segment"], df["selected_variant"]).reindex(
        index=seg_order, columns=VARIANT_ORDER, fill_value=0
    )
    seg_display = seg_ct.copy().astype(object)
    for seg in seg_ct.index:
        row_sum = seg_ct.loc[seg].sum()
        for col in VARIANT_ORDER:
            c = int(seg_ct.loc[seg, col])
            pct = (c / row_sum * 100) if row_sum > 0 else 0.0
            seg_display.loc[seg, col] = f"{c} ({pct:.0f}%)"
    seg_display["Toplam"] = seg_ct.sum(axis=1)

    print("\n3) SEGMENT BAZLI VARYANT KIRILIMI")
    print("-" * 78)
    print(seg_display.to_string())

    # Ek: Position bias kontrol özeti (varsa)
    if "selected_position" in df.columns:
        valid_pos = df["selected_position"].dropna().astype(int)
        if len(valid_pos) > 0:
            pos_counts = valid_pos.value_counts().reindex([1, 2, 3], fill_value=0)
            pos_str = " | ".join(
                f"Pozisyon {pos}: {int(cnt)} ({cnt / len(valid_pos) * 100:.1f}%)"
                for pos, cnt in pos_counts.items()
            )
            print("\n[*] POZİSYON YANLILIĞI DENETİMİ (NONE hariç seçilen sıra dağılımı)")
            print(f"    {pos_str}")

    print("=" * 78)
    return pref_df, stats_df, seg_ct


def configure_matplotlib_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.edgecolor": "#CBD5E1",
            "axes.linewidth": 0.9,
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
            "text.color": "#0F172A",
            "axes.labelcolor": "#1E293B",
            "xtick.color": "#334155",
            "ytick.color": "#334155",
        }
    )


def plot_variant_preference(df: pd.DataFrame, out_path: Path) -> None:
    total = len(df)
    counts = df["selected_variant"].value_counts().reindex(VARIANT_ORDER, fill_value=0)
    pcts = (counts / total * 100).values

    fig, ax = plt.subplots(figsize=(9.5, 5.6), dpi=300)
    x_labels = [VARIANT_SHORT_LABELS[v] for v in VARIANT_ORDER]
    colors = [VARIANT_COLORS[v] for v in VARIANT_ORDER]

    bars = ax.bar(x_labels, pcts, color=colors, width=0.56, edgecolor="none", zorder=3)

    ax.yaxis.grid(True, linestyle="--", alpha=0.45, color="#CBD5E1", zorder=0)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    max_pct = max(pcts.max(), 10)
    ax.set_ylim(0, min(100, max_pct * 1.28 + 6))
    ax.set_ylabel("Tercih Oranı (%)", fontsize=11, fontweight="bold", labelpad=10)
    ax.set_title(
        f"Pingsy Değer Önerisi Tercih Dağılımı (N = {total} Sentetik Katılımcı)",
        fontsize=13.5,
        fontweight="bold",
        pad=18,
        color="#0F172A",
    )

    for bar, count, pct, v in zip(bars, counts.values, pcts, VARIANT_ORDER):
        sub = df[df["selected_variant"] == v]
        mean_click = sub["click_intent"].mean() if len(sub) > 0 else 0.0
        label = f"%{pct:.1f}\n(n={count})"
        if len(sub) > 0:
            label += f"\nTıklama: {mean_click:.1f}/5"
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + max_pct * 0.03 + 0.8,
            label,
            ha="center",
            va="bottom",
            fontsize=9.2,
            fontweight="bold",
            color="#1E293B",
        )

    fig.text(
        0.5,
        0.015,
        "Metodoloji: Her çağrıda A/B/C sırası rastgele karıştırıldı (position bias kontrolü) ve anti-sycophancy kuralı uygulandı.",
        ha="center",
        fontsize=8.5,
        color="#64748B",
        style="italic",
    )
    plt.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def plot_segment_breakdown(seg_ct: pd.DataFrame, out_path: Path) -> None:
    row_totals = seg_ct.sum(axis=1)
    pct_df = seg_ct.div(row_totals.replace(0, 1), axis=0) * 100

    fig, ax = plt.subplots(figsize=(10.5, 5.8), dpi=300)

    segments = list(seg_ct.index)
    y_positions = list(range(len(segments)))
    y_labels = [
        f"{SEGMENT_LABELS.get(seg, seg)}\n(n={int(row_totals.loc[seg])})" for seg in segments
    ]

    left_offsets = [0.0] * len(segments)
    for variant in VARIANT_ORDER:
        values = pct_df[variant].values
        raw_counts = seg_ct[variant].values
        bars = ax.barh(
            y_positions,
            values,
            left=left_offsets,
            height=0.56,
            color=VARIANT_COLORS[variant],
            label=VARIANT_LABELS[variant],
            edgecolor="#FFFFFF",
            linewidth=1.4,
            zorder=3,
        )

        for idx, (bar, val, cnt) in enumerate(zip(bars, values, raw_counts)):
            if val >= 8.5:
                text_color = "#FFFFFF" if variant in {"A", "B", "NONE"} else "#0F172A"
                ax.text(
                    left_offsets[idx] + val / 2,
                    bar.get_y() + bar.get_height() / 2,
                    f"%{val:.0f}\n({int(cnt)})",
                    ha="center",
                    va="center",
                    fontsize=8.8,
                    fontweight="bold",
                    color=text_color,
                    zorder=4,
                )
            elif val > 0:
                text_color = "#FFFFFF" if variant in {"A", "B", "NONE"} else "#0F172A"
                ax.text(
                    left_offsets[idx] + val / 2,
                    bar.get_y() + bar.get_height() / 2,
                    f"{int(cnt)}",
                    ha="center",
                    va="center",
                    fontsize=8,
                    fontweight="bold",
                    color=text_color,
                    zorder=4,
                )
        left_offsets = [lo + float(v) for lo, v in zip(left_offsets, values)]

    ax.set_yticks(y_positions)
    ax.set_yticklabels(y_labels, fontsize=9.8, fontweight="bold")
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("Segment İçi Tercih Payı (%)", fontsize=10.8, fontweight="bold", labelpad=10)
    fig.suptitle(
        "Segmentlere Göre Değer Önerisi Tercihi (Yüzdesel Kırılım)",
        fontsize=13.5,
        fontweight="bold",
        y=0.98,
        color="#0F172A",
    )
    ax.xaxis.grid(True, linestyle="--", alpha=0.45, color="#CBD5E1", zorder=0)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, 1.12),
        ncol=4,
        frameon=False,
        fontsize=9.0,
    )

    plt.tight_layout(rect=(0, 0, 1, 0.90))
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def cluster_objections_with_gemini(df: pd.DataFrame) -> tuple[ObjectionSummaryReport, str]:
    client, model_name = build_client()

    lines = []
    for _, row in df.iterrows():
        lines.append(
            f"- [{row['persona_id']} | segment={row['segment']} | seçim={row['selected_variant']} | "
            f"click={row['click_intent']} | trust={row['trust_score']}]: {row['main_objection']}"
        )
    objections_block = "\n".join(lines)

    prompt = (
        "Aşağıda Pingsy (web/mobil ağ teşhis ve ping/jitter ölçüm aracı) için yapılan sentetik "
        "pazar araştırmasında katılımcıların belirttiği TÜM ana itirazlar (`main_objection`) yer alıyor.\n\n"
        f"{objections_block}\n\n"
        "GÖREV:\n"
        "1. Bu itirazların tamamını analiz et ve en sık tekrar eden TAM 5 ana itiraz temasında grupla.\n"
        "2. Temaları en sık geçenden en aza doğru sırala.\n"
        "3. Her tema için somut `persona_ids`, net Türkçe özet, ham veriden kısa bir örnek alıntı ve "
        "Pingsy ürün/pazarlama ekibinin hemen uygulayabileceği somut bir aksiyon önerisi üret.\n"
        "4. Yanıtı yalnızca istenen JSON şemasıyla ve Türkçe olarak ver."
    )

    last_error: Exception | None = None
    for attempt in range(1, 5):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=(
                        "Sen deneyimli bir Ürün Araştırmacısı (UX/Market Researcher) ve büyüme stratejistisin. "
                        "Nitel kullanıcı itirazlarını abartmadan, veriye sadık kalarak tematik olarak kümeler ve "
                        "aksiyon alınabilir ürün içgörüleri çıkarırsın."
                    ),
                    temperature=0.3,
                    response_mime_type="application/json",
                    response_schema=ObjectionSummaryReport,
                ),
            )
            parsed = getattr(response, "parsed", None)
            if isinstance(parsed, ObjectionSummaryReport):
                return parsed, model_name
            text = (response.text or "").strip()
            return ObjectionSummaryReport.model_validate_json(text), model_name
        except errors.APIError as exc:
            last_error = exc
            code = getattr(exc, "code", None)
            msg = str(exc)
            if "PerDay" in msg or "requests per day" in msg.lower():
                raise RuntimeError(
                    f"Model '{model_name}' için günlük ücretsiz kota doldu. "
                    ".env içindeki GEMINI_MODEL değerini değiştirip `py analyze.py` komutunu tekrar çalıştır."
                ) from exc
            if (code == 429 or "429" in msg or code in {500, 502, 503, 504}) and attempt < 4:
                wait_s = 15 * attempt
                print(f"[RETRY {attempt}/4] İtiraz kümeleme çağrısında hata ({code}), {wait_s} sn bekleniyor...")
                time.sleep(wait_s)
                continue
            raise

    assert last_error is not None
    raise last_error


def write_summary_report(
    df: pd.DataFrame,
    pref_df: pd.DataFrame,
    stats_df: pd.DataFrame,
    seg_ct: pd.DataFrame,
    clustered: ObjectionSummaryReport | None,
    model_name: str | None,
) -> None:
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    total = len(df)

    md_lines: list[str] = [
        "# Pingsy Sentetik Pazar Araştırması — Özet Rapor",
        "",
        f"> **Oluşturulma:** {generated_at} | **Örneklem:** N = {total} sentetik persona"
        + (f" | **Kümeleme Modeli:** `{model_name}`" if model_name else ""),
        "",
        "## 1. Nicel Özet",
        "",
        "### Varyant Tercih Dağılımı",
        "",
        "| Varyant | Adet | Oran (%) |",
        "| :--- | ---: | ---: |",
    ]
    for _, row in pref_df.iterrows():
        md_lines.append(f"| {row['Varyant']} | {int(row['Adet'])} | %{row['Oran (%)']:.1f} |")

    md_lines.extend(
        [
            "",
            "### Varyant Bazlı Tıklama Niyeti ve Güven Skorları (1–5)",
            "",
            "| Varyant | n | Click Intent Ort. | Click Std | Trust Score Ort. | Trust Std |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for _, row in stats_df.iterrows():
        md_lines.append(
            f"| {row['Varyant']} | {row['n']} | {row['Click Ort.']} | {row['Click Std']} | "
            f"{row['Trust Ort.']} | {row['Trust Std']} |"
        )

    md_lines.extend(
        [
            "",
            "### Segment Bazlı Kırılım",
            "",
            "| Segment | A | B | C | NONE | Toplam |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for seg in seg_ct.index:
        row_total = int(seg_ct.loc[seg].sum())
        cells = []
        for col in VARIANT_ORDER:
            c = int(seg_ct.loc[seg, col])
            pct = (c / row_total * 100) if row_total > 0 else 0.0
            cells.append(f"{c} (%{pct:.0f})")
        md_lines.append(f"| `{seg}` | {cells[0]} | {cells[1]} | {cells[2]} | {cells[3]} | {row_total} |")

    md_lines.extend(
        [
            "",
            "## 2. En Sık Tekrar Eden 5 Ana İtiraz Teması (`main_objection`)",
            "",
        ]
    )

    if clustered is None:
        md_lines.append("_`--skip-llm` seçildiği için otomatik itiraz kümelemesi çalıştırılmadı._")
    else:
        md_lines.append(f"**Yönetici Özeti:** {clustered.executive_takeaway}")
        md_lines.append("")
        sorted_themes = sorted(
            clustered.top_5_themes,
            key=lambda item: item.estimated_count,
            reverse=True,
        )
        for idx, theme in enumerate(sorted_themes, start=1):
            pids = ", ".join(theme.persona_ids)
            md_lines.extend(
                [
                    f"### {idx}. {theme.theme_title} _(Tahmini {theme.estimated_count} kişi)_",
                    f"- **İlgili Personalar:** `{pids}`",
                    f"- **Özet:** {theme.summary}",
                    f"- **Örnek İtiraz:** _\"{theme.sample_quote}\"_",
                    f"- **Pingsy İçin Aksiyon Önerisi:** {theme.product_action}",
                    "",
                ]
            )

    REPORT_PATH.write_text("\n".join(md_lines).strip() + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Pingsy sentetik anket analiz ve grafik üreticisi.")
    parser.add_argument(
        "--skip-llm",
        action="store_true",
        help="Gemini ile 5 itiraz teması kümelemesini atlar, yalnızca tablo ve grafikleri üretir.",
    )
    return parser.parse_args()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = parse_args()
    df = load_merged_data()
    pref_df, stats_df, seg_ct = print_terminal_tables(df)

    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    configure_matplotlib_style()

    pref_chart = CHARTS_DIR / "variant_preference.png"
    seg_chart = CHARTS_DIR / "segment_breakdown.png"
    plot_variant_preference(df, pref_chart)
    plot_segment_breakdown(seg_ct, seg_chart)
    print(f"\n[OK] Grafikler kaydedildi:\n  - {pref_chart}\n  - {seg_chart}")

    clustered: ObjectionSummaryReport | None = None
    model_name: str | None = None
    if not args.skip_llm:
        print("\n[LLM] Tüm main_objection metinleri tek Gemini çağrısıyla 5 ana temada kümeleniyor...", flush=True)
        clustered, model_name = cluster_objections_with_gemini(df)
        print("[OK] 5 ana itiraz teması çıkarıldı.")

    write_summary_report(df, pref_df, stats_df, seg_ct, clustered, model_name)
    print(f"[OK] Özet rapor yazıldı: {REPORT_PATH}")


if __name__ == "__main__":
    main()
