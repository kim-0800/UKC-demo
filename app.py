import streamlit as st
import requests
import xml.etree.ElementTree as ET
from datetime import datetime

# -----------------------------
# 頁面設定
# -----------------------------
st.set_page_config(
    page_title="高雄港 UKC 動態評估系統",
    page_icon="🚢",
    layout="wide"
)

st.title("🚢 高雄港 UKC 動態評估系統")
st.caption("Kaohsiung Port Under Keel Clearance Demo")

# -----------------------------
# 航道設定
# -----------------------------
LOCATIONS = {
    "一港口": 12.5,
    "二港口": 17.6,
    "過港隧道頂": 14.0
}

TIDE_URL = "https://isohe.ihmt.gov.tw/opendata/Tide?port=KH&format=XML"

# 垂直基準尚未確認前，禁止正式 UKC 計算
DATUM_CONFIRMED = False

# -----------------------------
# 潮汐資料處理
# -----------------------------
def get_tag_text(element, tag_name):
    """從 XML 節點及其子節點尋找指定欄位。"""
    for node in element.iter():
        if node.tag.split("}")[-1] == tag_name:
            if node.text:
                return node.text.strip()
    return None


@st.cache_data(ttl=60)
def get_tide_data():
    """取得高雄港潮汐 XML 資料。"""
    response = requests.get(TIDE_URL, timeout=15)
    response.raise_for_status()

    root = ET.fromstring(response.content)

    records = []

    # 尋找同時包含時間與 TWVD 潮位的 XML 節點
    for element in root.iter():
        date_text = get_tag_text(element, "DateTime")
        tide_text = get_tag_text(element, "Tide_TWVD_m")

        if date_text and tide_text:
            try:
                tide_value = float(tide_text)
                date_value = datetime.fromisoformat(
                    date_text.replace("Z", "+00:00")
                )

                records.append({
                    "time": date_value,
                    "tide": tide_value
                })
            except (ValueError, TypeError):
                continue

    # 去除重複紀錄
    unique_records = {
        (item["time"], item["tide"]): item
        for item in records
    }

    records = list(unique_records.values())
    records.sort(key=lambda x: x["time"])

    if not records:
        raise ValueError(
            "XML 中找不到可辨識的 DateTime 與 Tide_TWVD_m 資料，"
            "請檢查資料格式與欄位名稱。"
        )

    return records


# -----------------------------
# 使用者介面
# -----------------------------
st.subheader("航道與船舶資料")

col1, col2 = st.columns(2)

with col1:
    location = st.selectbox(
        "選擇評估位置",
        list(LOCATIONS.keys())
    )

    reference_depth = LOCATIONS[location]

with col2:
    draft = st.number_input(
        "船舶吃水（公尺）",
        min_value=0.1,
        max_value=30.0,
        value=10.0,
        step=0.1
    )

st.divider()

# -----------------------------
# 潮汐資訊
# -----------------------------
st.subheader("即時潮汐資訊")

if st.button("🔄 重新取得潮汐資料"):
    st.cache_data.clear()

try:
    records = get_tide_data()

    latest = records[-1]
    tide_level = latest["tide"]
    tide_time = latest["time"]

    st.success("潮汐資料取得成功")

    # 判斷漲潮或退潮
    if len(records) >= 2:
        previous = records[-2]
        difference = tide_level - previous["tide"]

        if difference > 0.01:
            tide_status = "漲潮中"
        elif difference < -0.01:
            tide_status = "退潮中"
        else:
            tide_status = "潮位變化不明顯"
    else:
        tide_status = "資料不足，無法判斷潮汐方向"

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "最新潮位",
        f"{tide_level:.2f} m"
    )

    col2.metric(
        "潮汐狀態",
        tide_status
    )

    col3.metric(
        "航道參考水深",
        f"{reference_depth:.2f} m"
    )

    st.caption(
        f"資料時間：{tide_time.strftime('%Y-%m-%d %H:%M:%S %z')}"
    )

    st.divider()

    # -----------------------------
    # UKC 評估
    # -----------------------------
    st.subheader("UKC 安全評估")

    if not DATUM_CONFIRMED:
        st.warning(
            "目前尚未確認潮位資料與航道水深圖使用相同的垂直基準，"
            "因此暫不計算可用水深及 UKC 安全等級。"
        )

    else:
        # 僅在完成垂直基準確認後啟用
        available_depth = reference_depth + tide_level
        ukc_margin = (
            (available_depth - draft) / draft
        ) * 100

        col1, col2 = st.columns(2)

        col1.metric(
            "可用總水深",
            f"{available_depth:.2f} m"
        )

        col2.metric(
            "UKC 裕度",
            f"{ukc_margin:.1f}%"
        )

        if ukc_margin >= 15:
            st.success("🟢 安全：UKC 裕度達 15% 以上")
        elif ukc_margin >= 10:
            st.warning("🟡 注意：UKC 裕度介於 10% 至 15%")
        else:
            st.error("🔴 危險：UKC 裕度低於 10%")

except Exception as error:
    st.error("目前無法取得有效潮汐資料。")
    st.caption(f"錯誤資訊：{error}")

st.divider()

st.caption(
    "本系統為 Demo 展示用途，並非正式航行安全或引水決策依據。"
)