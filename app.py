import inspect
from datetime import datetime
from pathlib import Path

import streamlit as st

# Semua logika Hebo (prompt, penilai keselamatan, pemanggilan Gemini) ada di hebo_core.py
from hebo_core import GAYA, KONTAK_BANTUAN, proses

BASE_DIR = Path(__file__).parent
LOGO = BASE_DIR / "assets" / "logo.png"
FAVICON = BASE_DIR / "assets" / "favicon.png"

# Pilihan "Bagaimana perasaanmu hari ini?" -> kalimat pembuka yang dikirim
MOODS = [
    ("😔", "Lelah", "Hari ini aku merasa lelah."),
    ("😰", "Cemas", "Aku lagi merasa cemas."),
    ("😡", "Kesal", "Aku lagi merasa kesal."),
    ("😶", "Hampa", "Aku merasa hampa hari ini."),
    ("🙂", "Cukup Baik", "Hari ini aku merasa cukup baik."),
]

# Kartu topik: (emoji, judul, keterangan). Judul dikirim sebagai pesan pembuka.
TOPIK = [
    ("💭", "Aku lagi overthinking akhir-akhir ini", "Susah berhenti mikirin banyak hal"),
    ("🌧️", "Rasanya capek banget sama rutinitas", "Kehilangan energi belakangan ini"),
    ("😮‍💨", "Hari ini berat, cuma butuh didengarkan", "Butuh tempat cerita tanpa dihakimi"),
    ("🧘", "Bantu aku tenangin pikiran sebentar", "Panduan pernapasan & meditasi singkat"),
]

# ============================================================
# TAMPILAN
# ============================================================
st.set_page_config(
    page_title="Hebomy",
    page_icon=str(FAVICON) if FAVICON.exists() else "🌸",
    layout="centered",
    initial_sidebar_state="expanded",
)


def lebar_penuh() -> dict:
    """Argumen agar tombol selebar kolom, kompatibel dengan versi Streamlit baru dan lama."""
    params = inspect.signature(st.button).parameters
    if "width" in params:
        return {"width": "stretch"}
    return {"use_container_width": True}


CSS = """
<style>
:root {
    --garis: rgba(128, 128, 128, .30);
    --permukaan: rgba(128, 128, 128, .10);
    --permukaan-hover: rgba(128, 128, 128, .20);
}

/* ---------- umum ---------- */
.block-container { padding-top: 4.5rem; max-width: 760px; }
.hero-title { font-size: 2.6rem; font-weight: 800; line-height: 1.1; color: inherit; }
.hero-sub { color: inherit; opacity: .75; font-size: 1rem; margin-top: .35rem; }
.section-title { font-size: 1.25rem; font-weight: 700; margin: 1.6rem 0 .7rem 0; color: inherit; }

/* ---------- sidebar (latar dibiarkan mengikuti tema) ---------- */
[data-testid="stSidebar"] { border-right: 1px solid var(--garis); }
.side-brand { font-weight: 800; font-size: 1.2rem; line-height: 1.15; color: inherit; }
.side-brand span { display: block; font-weight: 400; font-size: .9rem; opacity: .75; }
.side-note { font-size: .8rem; line-height: 1.35; margin-top: .6rem; opacity: .75; }
[data-testid="stSidebar"] [data-testid="stExpander"] {
    background: transparent; border: 1px solid var(--garis); border-radius: 10px;
}
[data-testid="stSidebar"] .stButton > button,
[data-testid="stSidebar"] .stDownloadButton > button {
    background: transparent; border: 1px solid var(--garis); border-radius: 8px;
}
[data-testid="stSidebar"] .stButton > button:hover,
[data-testid="stSidebar"] .stDownloadButton > button:hover {
    background: var(--permukaan-hover);
}

/* ---------- pilihan suasana hati (pil) ---------- */
.st-key-mood_row [data-testid="stHorizontalBlock"] {
    flex-wrap: wrap; gap: .5rem;
}
.st-key-mood_row [data-testid="stColumn"],
.st-key-mood_row [data-testid="column"] {
    width: auto !important; flex: 0 0 auto !important; min-width: 0 !important;
}
.st-key-mood_row button {
    border-radius: 999px; padding: .3rem 1rem; min-height: 0;
    background: var(--permukaan); border: 1px solid var(--garis);
}
.st-key-mood_row button p {
    white-space: nowrap; overflow: visible; text-overflow: clip;
}
.st-key-mood_row button:hover { background: var(--permukaan-hover); }

/* ---------- kartu topik ---------- */
.st-key-topik button {
    justify-content: flex-start; text-align: left;
    border-radius: 12px; padding: .9rem 1rem; min-height: 5rem; height: 100%;
    background: var(--permukaan); border: 1px solid var(--garis);
}
.st-key-topik button:hover { background: var(--permukaan-hover); }
.st-key-topik button [data-testid="stMarkdownContainer"] {
    display: flex; flex-direction: column; align-items: flex-start;
    text-align: left; width: 100%;
}
.st-key-topik button p {
    text-align: left; margin: 0;
    white-space: normal; overflow: visible; text-overflow: clip;
}
.st-key-topik button p + p { font-size: .85rem; font-weight: 400; opacity: .7; margin-top: .25rem; }

/* ---------- kolom ketik ---------- */
[data-testid="stChatInput"] { border-radius: 14px; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ---------- keadaan sesi ----------
if "setuju" not in st.session_state:
    st.session_state.setuju = False
if "pesan" not in st.session_state:
    st.session_state.pesan = []


def buat_catatan() -> str:
    baris = [
        "Catatan percakapan Hebomy",
        datetime.now().strftime("Disimpan: %d-%m-%Y %H:%M"),
        "Catatan ini hanya ada di perangkatmu.",
        "",
    ]
    for m in st.session_state.pesan:
        nama = "Aku" if m["role"] == "user" else "Hebo"
        baris.append(f"{nama}: {m['content']}")
        baris.append("")
    return "\n".join(baris)


# ---------- sidebar ----------
with st.sidebar:
    kolom_logo, kolom_nama = st.columns([1, 3], vertical_alignment="center")
    if LOGO.exists():
        kolom_logo.image(str(LOGO), width=48)
    kolom_nama.markdown(
        '<div class="side-brand">Hebomy<span>Teman Cerita AI</span></div>',
        unsafe_allow_html=True,
    )
    st.divider()

    gaya_key = st.radio(
        "Gaya Teman Cerita",
        options=list(GAYA.keys()),
        format_func=lambda k: GAYA[k]["label"],
        key="gaya",
    )
    st.divider()

    with st.expander("🆘 Butuh bantuan darurat?", expanded=True):
        st.markdown("Jika kamu atau orang lain dalam bahaya sekarang, segera hubungi:")
        st.markdown(KONTAK_BANTUAN)
    st.divider()

    if st.button("🗑️ Sesi Baru", key="sesi_baru", **lebar_penuh()):
        st.session_state.pesan = []
        st.session_state.pop("antrean", None)
        st.session_state.pop("pasca_krisis", None)
        st.rerun()

    # Tombol Simpan Catatan diisi di akhir skrip supaya selalu memuat pesan terbaru
    slot_simpan = st.empty()
    st.markdown(
        '<div class="side-note">🔒 Percakapan tidak disimpan oleh aplikasi ini dan '
        "hilang saat sesi ditutup. Teks diproses oleh layanan AI (Google Gemini), "
        "jadi jangan menuliskan data pribadi yang sensitif.</div>",
        unsafe_allow_html=True,
    )

# ---------- kepala halaman ----------
kiri, kanan = st.columns([5, 2], vertical_alignment="center")
with kanan.popover("🆘 Bantuan darurat", **lebar_penuh()):
    st.markdown("Jika kamu atau orang lain dalam bahaya sekarang, segera hubungi:")
    st.markdown(KONTAK_BANTUAN)

kolom_logo, kolom_judul = st.columns([1, 4], vertical_alignment="center")
if LOGO.exists():
    kolom_logo.image(str(LOGO), width=96)
kolom_judul.markdown(
    '<div class="hero-title">Hebomy</div>'
    '<div class="hero-sub">Teman cerita berbasis AI. '
    "Bukan pengganti psikolog atau layanan darurat.</div>",
    unsafe_allow_html=True,
)

# ---------- persetujuan (wajib sebelum chat) ----------
if not st.session_state.setuju:
    st.markdown('<div class="section-title">Sebelum mulai</div>', unsafe_allow_html=True)
    st.markdown(
        "- Hebomy adalah **AI**, bukan manusia, psikolog, atau terapis.\n"
        "- Hebomy tidak memberi diagnosis atau saran obat.\n"
        "- Dalam keadaan darurat, hubungi layanan darurat atau profesional.\n"
        "- Ini versi uji coba. Teks percakapan diproses oleh layanan AI "
        "(Google Gemini)."
    )
    if st.checkbox("Aku paham dan berusia 18 tahun ke atas") and st.button("Mulai"):
        st.session_state.setuju = True
        st.rerun()
    st.stop()

# ---------- pesan dari tombol (suasana hati / topik) ----------
tertunda = st.session_state.pop("antrean", None)

# ---------- layar awal: hanya tampil sebelum ada percakapan ----------
if not st.session_state.pesan and tertunda is None:
    st.markdown(
        '<div class="section-title">Bagaimana perasaanmu hari ini?</div>',
        unsafe_allow_html=True,
    )
    with st.container(key="mood_row"):
        kolom_mood = st.columns(len(MOODS))
        for kolom, (emoji, nama, kalimat) in zip(kolom_mood, MOODS):
            if kolom.button(f"{emoji} {nama}", key=f"mood_{nama}"):
                st.session_state.antrean = kalimat
                st.rerun()

    st.markdown(
        '<div class="section-title">Atau mulai dari topik ini:</div>',
        unsafe_allow_html=True,
    )
    with st.container(key="topik"):
        for baris in (TOPIK[0:2], TOPIK[2:4]):
            kolom_topik = st.columns(2)
            for kolom, (emoji, judul, ket) in zip(kolom_topik, baris):
                if kolom.button(
                    f"{emoji} **{judul}**\n\n{ket}",
                    key=f"topik_{judul}",
                    **lebar_penuh(),
                ):
                    st.session_state.antrean = judul
                    st.rerun()

# ---------- riwayat chat ----------
AVATAR_BOT = str(LOGO) if LOGO.exists() else None
for m in st.session_state.pesan:
    avatar = AVATAR_BOT if m["role"] == "assistant" else None
    with st.chat_message(m["role"], avatar=avatar):
        st.markdown(m["content"])

# ---------- input dan balasan ----------
prompt = st.chat_input("Ceritakan apa yang kamu rasakan...") or tertunda

if prompt:
    st.session_state.pesan.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant", avatar=AVATAR_BOT):
        hasil = proses(
            st.session_state.pesan,
            gaya=gaya_key,
            pasca_krisis=st.session_state.get("pasca_krisis", False),
        )
        if hasil.penilai_gagal:
            st.warning("Penilai keselamatan sedang tidak aktif (hanya daftar frasa yang berjalan).")

        if hasil.jenis == "DIRI":
            st.session_state.pasca_krisis = True  # percakapan lanjut dengan hati-hati
            jawaban = hasil.teks_tetap  # berskrip, bukan generasi bebas
            st.markdown(jawaban)
        else:
            try:
                jawaban = st.write_stream(hasil.aliran)
                if not jawaban:
                    jawaban = "Maaf, aku kesulitan menjawab itu. Bisa kamu ceritakan dengan cara lain?"
                    st.write(jawaban)
            except Exception as e:
                jawaban = "Maaf, ada gangguan teknis. Coba lagi sebentar ya."
                st.write(jawaban)
                st.error(f"Detail error (untuk developer): {e}")
            if hasil.tambahan:
                st.info(hasil.tambahan)
                jawaban += "\n\n" + hasil.tambahan
    st.session_state.pesan.append({"role": "assistant", "content": jawaban})

# ---------- tombol Simpan Catatan (diisi terakhir agar memuat pesan terbaru) ----------
slot_simpan.download_button(
    "⬇️ Simpan Catatan",
    data=buat_catatan(),
    file_name=f"catatan-hebomy-{datetime.now():%Y%m%d-%H%M}.txt",
    mime="text/plain",
    disabled=not st.session_state.pesan,
    key="simpan_catatan",
    **lebar_penuh(),
)
