
import streamlit as st
import requests
import xml.etree.ElementTree as ET

from datetime import datetime


# ==================================================
# 1. 頁面設定
# ==================================================

st.set_page_config(
    page_title="高雄港 UKC 動態評估系統",
    page_icon="🚢",
    layout="wide"
)

st.title("🚢 高雄港 UKC 動態評估系統")
st.caption("Kaohsiung Port Under Keel Clearance Demo")


# ==================================================
# 2. 基本設定
# ==================================================

TIDE_URL = (
    "https://isohe.ihmt.gov.tw/"
    "opendata/Tide?port=KH&format=XML"
)

LOCATIONS = {
    "一港口": 12.5,
    "二港口": 17.6,
    "過港隧道頂": 14.0
}

# 垂直基準尚未完成確認
# 確認一致後才可以改成 True
DATUM_CONFIRMED = False

# 資料超過此時間就不顯示為最新資料
MAX_DATA_AGE_MINUTES = 30


# ==================================================
# 3. XML 標籤名稱處理
# ==================================================

def get_tag_name(tag):
    """
    去除 XML namespace，
    並統一轉換成小寫。
    """

    return tag.split("}")[-1].strip().lower()


# ==================================================
# 4. 取得及解析潮汐資料
# ==================================================

@st.cache_data(ttl=60)
def get_tide_data():

    response = requests.get(
        TIDE_URL,
        timeout=20,
        headers={
            "User-Agent": "Mozilla/5.0"
        }
    )

    response.raise_for_status()

    root = ET.fromstring(response.content)

    records = []
    parse_errors = []

    # 遍歷所有 XML 節點
    for element in root.iter():

        # 讀取目前節點的直接子節點
        data = {}

        for child in list(element):

            name = get_tag_name(child.tag)

            value = (
                child.text.strip()
                if child.text
                else ""
            )

            data[name] = value

        # 必須同時具有時間及相對潮位欄位
        if (
            "datetime" not in data
            or "tide_ref_m" not in data
        ):
            continue

        try:

            # 時間格式：YYYYMMDDHHMMSS
            date_value = datetime.strptime(
                data["datetime"],
                "%Y%m%d%H%M%S"
            )

            tide_ref = float(
                data["tide_ref_m"]
            )

            # 排除無效潮位
            if tide_ref == -999:
                continue

            # 讀取其他潮位欄位
            tide_twd = None
            tide_cdl = None

            if data.get("tide_twd_m"):
                tide_twd = float(
                    data["tide_twd_m"]
                )

            if data.get("tide_cdl_m"):
                tide_cdl = float(
                    data["tide_cdl_m"]
                )

            records.append({
                "time": date_value,
                "tide_ref": tide_ref,
                "tide_twd": tide_twd,
                "tide_cdl": tide_cdl
            })

        except (ValueError, TypeError) as error:

            if len(parse_errors) < 3:
                parse_errors.append(str(error))

    # 沒有找到有效資料時，回傳詳細錯誤
    if not records:

        root_name = get_tag_name(root.tag)

        child_names = [
            get_tag_name(child.tag)
            for child in list(root)
        ]

        raise ValueError(
            f"找不到有效潮汐資料。"
            f"XML 根節點：{root_name}；"
            f"第一層節點：{child_names}；"
            f"解析錯誤：{parse_errors}"
        )

    # 按照時間由舊到新排序
    records.sort(
        key=lambda item: item["time"]
    )

    # 去除重複時間紀錄
    unique_records = {}

    for item in records:
        unique_records[item["time"]] = item

    records = list(
        unique_records.values()
    )

    return records


# ==================================================
# 5. 航道及船舶設定
# ==================================================

st.subheader("航道與船舶資料")

col1, col2 = st.columns(2)

with col1:

    location = st.selectbox(
        "選擇評估位置",
        options=list(LOCATIONS.keys())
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


# ==================================================
# 6. 潮汐資訊
# ==================================================

st.subheader("即時潮汐資訊")

if st.button("🔄 重新取得潮汐資料"):

    get_tide_data.clear()


try:

    records = get_tide_data()

    # 最新一筆資料
    latest = records[-1]

    tide_level = latest["tide_ref"]
    tide_time = latest["time"]

    # ------------------------------------------------
    # 資料時間檢查
    # ------------------------------------------------

    now = datetime.now()

    data_age = (
        now - tide_time
    ).total_seconds() / 60

    if data_age < -5:

        st.warning(
            "資料時間晚於目前系統時間，"
            "請檢查資料來源時間與時區。"
        )

    elif data_age > MAX_DATA_AGE_MINUTES:

        st.warning(
            f"潮汐資料可能已過期，"
            f"距離資料時間約 {data_age:.0f} 分鐘。"
        )

    else:

        st.success("潮汐資料取得成功")

    # ------------------------------------------------
    # 漲潮及退潮判斷
    # ------------------------------------------------

    if len(records) >= 2:

        previous = records[-2]

        difference = (
            latest["tide_ref"]
            - previous["tide_ref"]
        )

        if difference > 0.01:

            tide_status = "漲潮中"

        elif difference < -0.01:

            tide_status = "退潮中"

        else:

            tide_status = "潮位變化不明顯"

    else:

        tide_status = "資料不足，無法判斷"

    # ------------------------------------------------
    # 顯示潮汐資料
    # ------------------------------------------------

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "最新相對潮位",
        f"{tide_level:.3f} m"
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
        "潮汐資料時間："
        + tide_time.strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    )

    st.caption(
        f"目前取得 {len(records)} 筆有效潮汐紀錄"
    )

    st.divider()

    # ==================================================
    # 7. UKC 安全評估
    # ==================================================

    st.subheader("UKC 安全評估")

    if not DATUM_CONFIRMED:

        st.warning(
            "目前尚未確認潮位資料與航道水深圖"
            "使用相同的垂直基準，"
            "暫不計算可用總水深及 UKC 安全等級。"
        )

        st.info(
            "潮汐資料已可獨立顯示。"
            "完成高程基準確認後即可啟用 UKC 評估。"
        )

    elif data_age > MAX_DATA_AGE_MINUTES or data_age < -5:

        st.error(
            "潮汐資料時間異常或已過期，"
            "暫停 UKC 評估。"
        )

    else:

        # 可用總水深
        available_depth = (
            reference_depth + tide_level
        )

        # UKC 裕度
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

        # 安全等級
        if ukc_ma