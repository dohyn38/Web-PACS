import base64
import hashlib
import io
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pydicom
import streamlit as st

from ai_xray import render_xray_classification
from PIL import Image

from page_meta import PAGE_ICONS, VIEWER_PAGE, case_status_display
from viewer_processing import ALGORITHMS, ALGORITHM_LABELS, compare_image
KST = timezone(timedelta(hours=9), name="KST")
ROI_FIELDS = ("x", "y", "width", "height")
CSV_COLOR = (45, 212, 191)
MANUAL_COLOR = (255, 38, 38)
ZOOM_STEP = 0.10
WHEEL_SETTLE_MS = 250

VIEWER_ASSETS = Path(__file__).resolve().parent / "assets" / "viewer"

IMAGE_CANVAS = st.components.v2.component(
    "pacs_smooth_roi_canvas",
    html=(VIEWER_ASSETS / "canvas.html").read_text(encoding="utf-8"),
    css=(VIEWER_ASSETS / "canvas.css").read_text(encoding="utf-8"),
    js=(VIEWER_ASSETS / "canvas.mjs").read_text(encoding="utf-8"),
)


def render_roi_legend():
    st.markdown(
        (VIEWER_ASSETS / "roi-legend.html").read_text(encoding="utf-8"),
        unsafe_allow_html=True,
    )


def case_storage_key(case):
    storage_id = case.get("storage_id")
    return ("case", storage_id) if storage_id else case["case_id"]


def case_widget_key(case_key):
    return f"new_{case_key[1]}" if isinstance(case_key, tuple) else case_key


def read_display_image(data):
    try:
        dataset = pydicom.dcmread(io.BytesIO(data))
        pixels = dataset.pixel_array
    except (
        pydicom.errors.InvalidDicomError, AttributeError, ValueError,
        RuntimeError, NotImplementedError,
    ) as error:
        raise ValueError("DICOM 픽셀을 읽을 수 없습니다.") from error

    photo = dataset.get("PhotometricInterpretation")
    if pixels.ndim != 2 or not pixels.size or photo not in {"MONOCHROME1", "MONOCHROME2"}:
        raise ValueError("한 장짜리 흑백 DICOM을 선택하세요.")

    display = pixels.astype(np.float32)
    display -= display.min()
    peak = display.max()
    if peak > 0:
        display *= 255 / peak
    if photo == "MONOCHROME1":
        display = 255 - display
    return display.astype(np.uint8)


def valid_roi(roi, width, height):
    if not isinstance(roi, dict) or any(type(roi.get(key)) is not int for key in ROI_FIELDS):
        return False
    return (
        0 <= roi["x"] < width
        and 0 <= roi["y"] < height
        and 0 < roi["width"] <= width - roi["x"]
        and 0 < roi["height"] <= height - roi["y"]
    )


def draw_rois(image, csv_roi, manual_roi):
    if csv_roi is None and manual_roi is None:
        return image

    marked = np.repeat(image[..., None], 3, axis=2)
    for roi, color in ((csv_roi, CSV_COLOR), (manual_roi, MANUAL_COLOR)):
        if roi is None:
            continue

        x, y = roi["x"], roi["y"]
        right, bottom = x + roi["width"], y + roi["height"]
        line = min(3, roi["width"], roi["height"])
        marked[y:y + line, x:right] = color
        marked[bottom - line:bottom, x:right] = color
        marked[y:bottom, x:x + line] = color
        marked[y:bottom, right - line:right] = color

    return marked


def get_case_memos(case_key):
    memo_store = st.session_state.setdefault("pacs_demo_case_memos", {})
    memos = memo_store.setdefault(case_key, [])

    image = st.session_state.get("pacs_demo_images", {}).get(case_key)
    old_memos = st.session_state.get("pacs_demo_review_memos", {})
    if image is not None and old_memos:
        fingerprint = hashlib.sha256(image["data"]).hexdigest()
        memos.extend(old_memos.pop((case_key, fingerprint), []))

    return memos


def render_review_memos(case_key, *, location, list_height=240):
    memos = get_case_memos(case_key)
    widget_key = case_widget_key(case_key)

    with st.container(border=True):
        st.markdown("**검토 메모**")
        with st.form(f"pacs_case_memo_{location}_{widget_key}", clear_on_submit=True):
            text = st.text_area(
                "새 메모",
                placeholder="이 케이스에서 확인한 내용을 기록하세요.",
                max_chars=1000,
                height=100,
            ).strip()
            submitted = st.form_submit_button("메모 저장", type="primary")

        if submitted:
            if text:
                memos.append({"text": text, "created_at": datetime.now(timezone.utc)})
                st.success("메모를 저장했습니다.")
            else:
                st.warning("메모 내용을 입력하세요.")

        if not memos:
            st.caption("저장된 메모가 없습니다.")
            return

        with st.container(height=list_height, border=False):
            for index, memo in enumerate(
                sorted(memos, key=lambda row: row["created_at"], reverse=True)
            ):
                if index:
                    st.divider()
                created = memo["created_at"].astimezone(KST)
                st.caption(created.strftime("%Y-%m-%d %H:%M:%S KST"))
                st.text(memo["text"])


def select_csv_roi(image_name, image_key, width, height, find_regions, previous):
    if find_regions is None:
        st.caption("CSV 의심 영역 보기 · 라벨 파일을 불러오지 못했습니다.")
        return None

    regions = [
        roi for roi in find_regions(Path(image_name).stem, width, height)
        if valid_roi(roi, width, height)
    ]
    if not regions:
        st.caption("CSV 의심 영역 보기 · 이 DICOM 파일명에 해당하는 유효한 의심 영역이 없습니다.")
        return None

    key = f"pacs_region_{image_key}"
    options = range(len(regions) + 1)
    if st.session_state.get(key) not in options:
        st.session_state[key] = regions.index(previous) + 1 if previous in regions else 0

    selected = st.selectbox(
        "CSV 의심 영역 보기",
        options,
        format_func=lambda index: "선택 안 함" if index == 0 else f"의심 영역 {index}",
        key=key,
    )
    return regions[selected - 1] if selected else None


def render_manual_roi(width, height, image_key, previous):
    defaults = previous or {
        "x": width // 4, "y": height // 4,
        "width": max(1, width // 4), "height": max(1, height // 4),
    }

    with st.expander("ROI 좌표 입력"):
        show_key = f"pacs_show_roi_{image_key}"
        st.session_state.setdefault(show_key, previous is not None)
        if not st.checkbox("직접 입력한 ROI 표시", key=show_key):
            return None

        bounds = (
            ("x", "X", 0, width - 1),
            ("y", "Y", 0, height - 1),
            ("width", "너비", 1, width),
            ("height", "높이", 1, height),
        )
        roi = {}
        for field, label, minimum, maximum in bounds:
            key = f"pacs_manual_{image_key}_{field}"
            st.session_state.setdefault(key, defaults[field])
            roi[field] = st.number_input(label, minimum, maximum, key=key)

        if not valid_roi(roi, width, height):
            st.warning("ROI가 영상 밖으로 나갑니다. 위치나 크기를 조절하세요.")
        return roi

def encode_png(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def make_saved_view(left, right):
    saved_image = Image.fromarray(left)
    if right is not None:
        width, height = saved_image.size
        comparison = Image.new("RGB", (width * 2 + 8, height), "#172033")
        comparison.paste(saved_image, (0, 0))
        comparison.paste(Image.fromarray(right), (width + 8, 0))
        saved_image = comparison

    return saved_image


def save_view_record(case_key, image_name, settings, left, right):
    records = st.session_state.setdefault("pacs_demo_saved_views", {})
    records.setdefault(case_key, []).append({
        **settings,
        "csv_roi": dict(settings["csv_roi"]) if settings["csv_roi"] else None,
        "manual_roi": dict(settings["manual_roi"]) if settings["manual_roi"] else None,
        "image_name": image_name,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "png": encode_png(make_saved_view(left, right)),
    })


def render_save_controls(image_key, case_key, image_name, settings, left, right,
                         processed, save_result, save_disabled_reason):
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        if st.button(
            "현재 영상 화면 저장",
            key=f"pacs_save_{image_key}",
            type="primary",
            disabled=save_disabled_reason is not None,
            help=save_disabled_reason,
            width="content",
        ):
            if save_result is None:
                save_view_record(case_key, image_name, settings, left, right)
                st.markdown(":green[저장됐습니다.]")
            else:
                save_result(settings, processed)


def crop_size(width, height, zoom):
    return (
        max(1, math.floor(width / zoom + 0.5)),
        max(1, math.floor(height / zoom + 0.5)),
    )


def read_canvas_view(action, width, height):
    zoom, x, y = (action.get(field) for field in ("zoom", "x", "y"))
    if not all(type(v) in (int, float) and math.isfinite(v) for v in (zoom, x, y)):
        return None
    if not 1.0 <= zoom <= 4.0:
        return None

    crop_w, crop_h = crop_size(width, height, zoom)
    max_x, max_y = width - crop_w, height - crop_h
    x = min(max_x, max(0, round(x)))
    y = min(max_y, max(0, round(y)))
    return (
        float(zoom),
        100.0 * x / max_x if max_x else 50.0,
        100.0 * y / max_y if max_y else 50.0,
    )


def render_smooth_image(left, right, zoom, x, y, drag_mode, image_key, settings, on_action):
    height, width = left.shape[:2]

    def roi_key(roi):
        return tuple(roi[field] for field in ROI_FIELDS) if roi else None

    signature = (
        image_key, roi_key(settings["csv_roi"]), roi_key(settings["manual_roi"]),
        settings["algorithm"], tuple(settings["algorithm_params"].items()), right is not None,
    )
    cache_key = "pacs_demo_canvas_sources"
    cached = st.session_state.get(cache_key)
    if not cached or cached[0] != signature:
        before_png = base64.b64encode(encode_png(Image.fromarray(left))).decode("ascii")
        after_png = (
            base64.b64encode(encode_png(Image.fromarray(right))).decode("ascii")
            if right is not None else None
        )
        cached = (signature, before_png, after_png)
        st.session_state[cache_key] = cached

    IMAGE_CANVAS(
        key=f"pacs_smooth_canvas_{image_key}",
        data={
            "before": cached[1], "after": cached[2], "width": width, "height": height,
            "zoom": zoom, "x": x, "y": y, "draw": drag_mode,
            "step": ZOOM_STEP, "settleMs": WHEEL_SETTLE_MS,
        },
        on_action_change=on_action,
    )


def render_processing_controls(image_key, last):
    algorithm_key = f"pacs_processing_{image_key}"
    default = last.get("algorithm")
    if st.session_state.get(algorithm_key) not in ALGORITHM_LABELS:
        st.session_state[algorithm_key] = default if default in ALGORITHM_LABELS else "clahe"
    algorithm = st.selectbox(
        "영상처리 알고리즘", tuple(ALGORITHM_LABELS),
        format_func=ALGORITHM_LABELS.get, key=algorithm_key,
    )
    previous = last.get("algorithm_params", {}) if algorithm == last.get("algorithm") else {}
    params = {}
    for name, spec in ALGORITHMS[algorithm]["params"].items():
        value = previous.get(name, spec["default"])
        key = f"pacs_param_{image_key}_{algorithm}_{name}"
        if algorithm == "otsu" and name == "blur":
            values = (0, *range(3, spec["max"] + 1, 2))
            params[name] = st.select_slider(spec["label"], values, value=value, key=key)
        else:
            params[name] = st.slider(
                spec["label"], spec["min"], spec["max"], value, spec["step"], key=key,
            )
    return algorithm, params


def render_roi_stats(stats):
    columns = st.columns(2)
    columns[0].metric("평균 밝기", f"{stats['mean']:.2f}")
    columns[1].metric("밝기 분산", f"{stats['var']:.2f}")
    histogram = stats["histogram"]
    st.bar_chart(
        {"픽셀 밝기": list(range(len(histogram))), "픽셀 수": histogram},
        x="픽셀 밝기", y="픽셀 수", height=200,
    )


def render_image_panel(original, image, case_key, find_regions, *,
                       save_result=None, save_disabled_reason=None, exam_type=None):
    height, width = original.shape
    image_key = f"{case_widget_key(case_key)}_{image['file_id']}"
    render_xray_classification(original, image_key, exam_type)
    canvas_key = f"pacs_smooth_canvas_{image_key}"
    zoom_key = f"pacs_zoom_{image_key}"
    x_key = f"pacs_view_x_percent_{image_key}"
    y_key = f"pacs_view_y_percent_{image_key}"
    drag_key = f"pacs_drag_roi_{image_key}"
    mode_key = f"pacs_roi_drag_enabled_{image_key}"
    compare_key = f"pacs_compare_default_{image_key}"

    records = st.session_state.setdefault("pacs_demo_view_records", {})
    last = records.get(case_key, {})
    if last.get("file_id") != image["file_id"]:
        last = {}

    st.session_state.setdefault(zoom_key, last.get("zoom", 1.0))
    st.session_state.setdefault(x_key, last.get("x_position", 50.0))
    st.session_state.setdefault(y_key, last.get("y_position", 50.0))
    st.session_state.setdefault(mode_key, last.get("roi_drag_enabled", True))
    st.session_state.setdefault(compare_key, last.get("compare", True))

    def reset_view():
        st.session_state[zoom_key] = 1.0
        st.session_state[x_key] = 50.0
        st.session_state[y_key] = 50.0

    def on_canvas_action():
        component_state = st.session_state.get(canvas_key) or {}
        action = component_state.get("action")
        if not isinstance(action, dict):
            return

        if action.get("kind") == "view":
            view = read_canvas_view(action, width, height)
            if view is not None:
                for key, value in zip((zoom_key, x_key, y_key), view):
                    st.session_state[key] = value
        elif action.get("kind") == "roi" and st.session_state.get(mode_key):
            if valid_roi(action, width, height):
                st.session_state[drag_key] = {
                    field: action[field] for field in ROI_FIELDS
                }

    image_area, control_area = st.columns([4, 1.45], gap="medium")

    with control_area:
        with st.container(border=True):
            st.markdown("**영상 조절 파라미터**")
            zoom = st.slider("확대 배율", 1.0, 4.0, step=ZOOM_STEP, key=zoom_key)
            x_position = st.slider(
                "좌우 위치", 0.0, 100.0, step=0.01, format="%.2f%%",
                key=x_key, disabled=zoom == 1.0,
            )
            y_position = st.slider(
                "상하 위치", 0.0, 100.0, step=0.01, format="%.2f%%",
                key=y_key, disabled=zoom == 1.0,
            )

            with st.expander("영상 기본 설정"):
                drag_mode = st.checkbox("마우스로 ROI 그리기", key=mode_key)
                compare = st.checkbox("전후 비교", key=compare_key)

            algorithm, parameters = (
                render_processing_controls(image_key, last) if compare else (None, {})
            )

        previous_roi = last.get("manual_roi")
        if not valid_roi(previous_roi, width, height):
            previous_roi = None
        if drag_mode:
            manual_roi = st.session_state.get(drag_key, previous_roi)
        else:
            manual_roi = render_manual_roi(width, height, image_key, previous_roi)

    invalid_roi = manual_roi is not None and not valid_roi(manual_roi, width, height)
    if invalid_roi:
        manual_roi = None

    with image_area:
        st.caption(f"{image['name']} · 원본 {width} × {height}")
        guide, csv_control = st.columns(2, gap="small", vertical_alignment="center")
        with guide:
            if drag_mode:
                st.caption("마우스 휠: 확대·축소 / 원본 영상 드래그: ROI 지정")
            else:
                st.caption("마우스 휠: 확대·축소 / ROI 좌표는 오른쪽에서 입력")
        with csv_control:
            csv_roi = select_csv_roi(
                image["name"], image_key, width, height, find_regions, last.get("csv_roi")
            )
        render_roi_legend()

    crop_w, crop_h = crop_size(width, height, zoom)
    x = round((width - crop_w) * x_position / 100)
    y = round((height - crop_h) * y_position / 100)
    viewport = np.s_[y:y + crop_h, x:x + crop_w]

    full_left = draw_rois(original, csv_roi, manual_roi)
    selected_roi = manual_roi or csv_roi
    processed = original
    full_right, stats = None, {}
    processing_error = "ROI 좌표를 수정하세요." if invalid_roi else None
    if not processing_error and (algorithm is not None or selected_roi is not None):
        signature = (image_key, algorithm, parameters, selected_roi)
        cache_key = "pacs_viewer_processing"
        cached = st.session_state.get(cache_key)
        try:
            if cached is None or cached[0] != signature:
                cached = (signature, compare_image(original, algorithm, parameters, selected_roi))
                st.session_state[cache_key] = cached
            processed, stats = cached[1]
            if compare:
                full_right = draw_rois(processed, csv_roi, manual_roi)
        except ValueError as error:
            processing_error = str(error)

    settings = {
        "file_id": image["file_id"],
        "csv_roi": csv_roi,
        "manual_roi": manual_roi,
        "roi_drag_enabled": drag_mode,
        "zoom": zoom,
        "x_position": x_position,
        "y_position": y_position,
        "compare": compare,
        "algorithm": algorithm,
        "algorithm_params": parameters,
        "roi_stats": stats,
        "roi_palette": "teal-red",
    }
    records[case_key] = settings
    left = full_left[viewport]
    right = full_right[viewport] if full_right is not None else None

    with image_area:
        st.caption(f"확대 배율 · {zoom:.2f}배")
        reset_column, save_column = st.columns(2, gap="small")
        with reset_column:
            st.button(
                "전체 영상으로 돌아가기",
                key=f"pacs_reset_{image_key}",
                on_click=reset_view,
                width="content",
            )

        with save_column:
            render_save_controls(
                image_key, case_key, image["name"], settings, left, right,
                processed, save_result, save_disabled_reason or processing_error,
            )

        if processing_error and not invalid_roi:
            st.error(processing_error)
        if full_right is not None:
            st.caption(f"왼쪽 원본 · 오른쪽 {ALGORITHM_LABELS[algorithm]}")
        render_smooth_image(
            full_left, full_right, zoom, x, y, drag_mode, image_key, settings,
            on_action=on_canvas_action,
        )
        if stats:
            with st.expander(f"{'처리 후' if compare else '원본'} ROI 분석", expanded=True):
                render_roi_stats(stats)


def render_viewer(find_regions=None):
    st.title(f"{PAGE_ICONS[VIEWER_PAGE]} {VIEWER_PAGE}")
    cases = st.session_state.get("pacs_demo_cases", [])
    patients = st.session_state.get("pacs_demo_patients", {})
    cases_by_key = {case_storage_key(case): case for case in cases}
    cases_by_patient = {patient_id: [] for patient_id in patients}

    for case in cases:
        patient_id = case.get("patient_id")
        if patient_id:
            cases_by_patient.setdefault(patient_id, []).append(case_storage_key(case))

    if not cases_by_patient:
        st.info("환자 접수·케이스 등록에서 환자를 먼저 등록하세요.")
        return

    patient_key = "pacs_viewer_patient"
    pending_case = st.session_state.pop("pacs_viewer_pending_case", None)
    pending_patient = cases_by_key.get(pending_case, {}).get("patient_id")

    if pending_patient in cases_by_patient:
        st.session_state[patient_key] = pending_patient
    elif st.session_state.get(patient_key) not in cases_by_patient:
        st.session_state.pop(patient_key, None)

    patient_id = st.selectbox(
        "환자 ID 선택", sorted(cases_by_patient, key=str.casefold),
        index=None, placeholder="환자를 먼저 선택하세요", key=patient_key,
    )
    if patient_id is None:
        return

    case_keys = cases_by_patient[patient_id]
    if not case_keys:
        st.info("이 환자에게 등록된 검사 케이스가 없습니다.")
        return

    selection_key = f"pacs_viewer_case_for_{patient_id}"
    if pending_case in case_keys:
        st.session_state[selection_key] = pending_case
    elif st.session_state.get(selection_key) not in case_keys:
        st.session_state.pop(selection_key, None)

    def case_label(key):
        case = cases_by_key[key]
        exam = (case.get("exam_type") or "X-ray").replace("X선", "X-ray")
        label, _ = case_status_display(case)
        return f"[{label}] {case['case_id']} · {exam}"

    case_key = st.selectbox(
        "검사 케이스 선택", case_keys, index=None, format_func=case_label,
        placeholder="이 환자의 검사 케이스를 선택하세요", key=selection_key,
    )
    if case_key is None:
        return

    label, color = case_status_display(cases_by_key[case_key])
    st.badge(label, color=color)

    image = st.session_state.get("pacs_demo_images", {}).get(case_key)
    if image is None:
        st.info("등록된 원본 영상이 없습니다. 케이스 접수 화면에서 DICOM을 등록하세요.")
    else:
        st.text(f"현재 영상: {image['name']}")
        try:
            if "display" not in image:
                image["display"] = read_display_image(image["data"])
            original = image["display"]
        except ValueError as error:
            st.error(str(error))
        else:
            render_image_panel(
                original, image, case_key, find_regions,
                exam_type=cases_by_key[case_key].get("exam_type") or "X-ray",
            )

    st.divider()
    render_review_memos(case_key, location="viewer", list_height=240)