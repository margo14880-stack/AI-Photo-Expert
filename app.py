"""
AI Photo Expert — the webpage.

How the pieces fit together
---------------------------
1. styles.css paints the dark layout.
2. photo_analysis.py measures the photo. It does not call a paid API.
3. This file connects the buttons to that measurement and draws the result.

Start the site from this folder:

    python -m streamlit run app.py

Or double-click run_app.bat on Windows.
"""

import html
from pathlib import Path

import streamlit as st

from photo_analysis import analyze_photo, make_sample_portrait, prepare_upload


st.set_page_config(
    page_title="AI Photo Expert",
    page_icon=":camera:",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def inject_css():
    css_path = Path(__file__).with_name("styles.css")
    css = css_path.read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def bullets(tips):
    items = "".join(f"<li>{html.escape(tip)}</li>" for tip in tips)
    return f"<ul>{items}</ul>"


def spec_list(pairs):
    cells = []
    for label, value in pairs:
        cells.append(
            "<div>"
            f"<dt>{html.escape(str(label))}</dt>"
            f"<dd>{html.escape(str(value))}</dd>"
            "</div>"
        )
    return f"<dl class='specs'>{''.join(cells)}</dl>"


def card(index, name, section, extra_html=""):
    return f"""
    <article class="card">
      <div class="card-kicker"><span>{index}</span><span>{html.escape(name)}</span></div>
      <h3>{html.escape(section["headline"])}</h3>
      <p class="summary">{html.escape(section["summary"])}</p>
      {extra_html}
      {bullets(section["tips"])}
    </article>
    """


def render_report(report):
    metrics = "".join(
        f"<div><span>{html.escape(label)}</span><strong>{html.escape(value)}</strong></div>"
        for label, value in report["metrics"]
    )
    saved = report["camera"].get("saved") or {}
    saved_html = ""
    if saved:
        saved_html = "<p class='summary'>Saved in the file</p>" + spec_list(saved.items())
    suggested_html = "<p class='summary'>A setup to try on a scene like this</p>" + spec_list(
        report["camera"]["suggestions"]
    )

    st.markdown(
        f"""
        <section class="report">
          <div class="score-row">
            <div class="score-ring" style="--p:{report["score"]}">
              <span>{report["score"]}</span>
            </div>
            <div class="score-copy">
              <h2>{html.escape(report["score_label"])}</h2>
              <p>{html.escape(report["summary"])}</p>
            </div>
          </div>
          <div class="metrics">{metrics}</div>
          <div class="grid">
            {card("01", "Lighting", report["lighting"])}
            {card("02", "Composition", report["composition"])}
            {card("03", "Pose", report["pose"])}
            {card("04", "Camera", report["camera"], saved_html + suggested_html)}
          </div>
          <p class="note">
            The score is a simple blend of brightness, contrast, placement, and edge detail.
            Nothing leaves your computer.
          </p>
        </section>
        """,
        unsafe_allow_html=True,
    )


def load_current_photo(uploaded, prefer_sample):
    """Return the photo to preview, plus the facts Analyze needs."""
    # The sample button wins for this visit until a different file is chosen.
    # Streamlit keeps the last upload, so a bare "if uploaded" would ignore the sample.
    if prefer_sample:
        image = make_sample_portrait()
        width, height = image.size
        return {
            "image": image,
            "exif": None,
            "width": width,
            "height": height,
            "source_id": "sample",
            "caption": f"Sample portrait  ·  {width} × {height}",
        }

    if uploaded is None:
        return None

    try:
        image, exif, width, height = prepare_upload(uploaded)
    except OSError:
        return {"error": True}

    return {
        "image": image,
        "exif": exif,
        "width": width,
        "height": height,
        "source_id": f"file:{uploaded.name}:{uploaded.size}",
        "caption": f"{uploaded.name}  ·  {width} × {height}",
    }


def main():
    if "photo_source" not in st.session_state:
        st.session_state.photo_source = None
    if "upload_token" not in st.session_state:
        st.session_state.upload_token = None
    if "analysis" not in st.session_state:
        st.session_state.analysis = None
    if "source_id" not in st.session_state:
        st.session_state.source_id = None

    inject_css()

    st.markdown(
        """
        <header class="hero">
          <p class="eyebrow">LOCAL PHOTO REVIEW</p>
          <h1>AI Photo Expert</h1>
          <p class="lede">
            Upload a photograph. The page reads its light, crop, and detail
            on this computer, then suggests a camera setup you can try next.
          </p>
        </header>
        """,
        unsafe_allow_html=True,
    )

    with st.expander("How this works"):
        st.markdown(
            """
            1. **Upload** a JPG, PNG, or WEBP — or use the sample portrait.
            2. The **preview** shows the photo after phone rotation is corrected.
            3. **Analyze Photo** measures brightness, contrast, color, sharpness, and where the bright area sits.
            4. Four sections explain lighting, composition, pose, and camera settings in everyday language.

            Pose tips come from how tight the crop is. This version does not detect a body.
            A paid vision model can be added later for hands, gaze, and expression.
            """
        )

    upload_column, preview_column = st.columns(2, gap="large")

    with upload_column:
        st.markdown("<p class='panel-label'>Your photo</p>", unsafe_allow_html=True)
        uploaded = st.file_uploader(
            "Upload a photo",
            type=["jpg", "jpeg", "png", "webp"],
            label_visibility="collapsed",
        )
        if st.button("Use a sample photo", width="stretch"):
            st.session_state.photo_source = "sample"
            st.session_state.analysis = None

    if uploaded is not None:
        token = f"file:{uploaded.name}:{uploaded.size}"
        if token != st.session_state.upload_token:
            st.session_state.upload_token = token
            st.session_state.photo_source = token
            st.session_state.analysis = None

    prefer_sample = st.session_state.photo_source == "sample"
    current = load_current_photo(uploaded, prefer_sample)

    with preview_column:
        st.markdown("<p class='panel-label'>Preview</p>", unsafe_allow_html=True)
        if current is not None and current.get("error"):
            st.error("That file could not be opened. Try a JPG, PNG, or WEBP photo.")
        elif current is None:
            st.markdown(
                """
                <div class="preview-empty">
                  <p>Your photo will appear here</p>
                  <span>JPG, PNG, or WEBP</span>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.image(current["image"], width="stretch")
            st.caption(current["caption"])

    analyze_clicked = st.button(
        "Analyze Photo",
        type="primary",
        width="stretch",
        disabled=not current or current.get("error") is True,
    )

    if current is None or current.get("error"):
        st.session_state.analysis = None
        st.session_state.source_id = None
    elif analyze_clicked:
        with st.spinner("Reading light, crop, and detail..."):
            st.session_state.analysis = analyze_photo(
                current["image"],
                exif=current["exif"],
                original_size=(current["width"], current["height"]),
            )
            st.session_state.source_id = current["source_id"]

    report = st.session_state.analysis
    if current is not None and report is not None and st.session_state.source_id == current["source_id"]:
        render_report(report)


if __name__ == "__main__":
    main()
