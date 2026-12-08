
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

# 尚未確認垂直基準一致，因此暫停 UKC 計算
DATUM_CONFIRMED = False

# 資料超過 30 分鐘視為過期
MAX_DATA_AGE_MINUTES = 30


# ==================================================
# 3. XML 標籤名稱處理
# ==================================================

def get_tag_name(tag):
    """移除 XML namespace，取得真正標籤名稱。"""
    return tag.split("}")[-1].strip()


# ==================================================
# 4. 取得潮汐資料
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
    tide_item_count = 0
    error_messages = []

    # 尋找所有 Tide_Item
    for item in root.iter():

        if get_tag_name(item.tag) != "Tide_Item":
            continue

        tide_item_count += 1

        # 讀取 Tide_Item 底下的欄位
        data = {}

        for child in list(item):

            tag = get_tag_name(child.tag)

            value = (
                child.text.strip()
                if child.text
                else ""
            )

            data[tag] = value

        try:

            # 讀取時間
            date_text = data.get("DateTime")

            if not date_text:
                raise ValueError("缺少 DateTime 欄位")

            date_value = datetime.strptime(
                date_text,
                "%Y%m%d%H%M%S"
            )

            # 讀取相對潮位
            tide_ref_text = data.get("Tide_REF_m")

            if not tide_ref_text:
                raise ValueError("缺少 Tide_REF_m 欄位")

            tide_ref = float(tide_ref_text)

            # 排除無效潮位
            if tide_ref == -999:
                continue

            # 讀取其他潮位資料
            tide_twd = None
            tide_cdl = None

            if data.get("Tide_TWD_m"):
                tide_twd = float(data["Tide_TWD_m"])

            if data.get("Tide_CDL_m"):
                tide_cdl = float(data["Tide_CDL_m"])

            records.append({
                "time": date_value,
                "tide_ref": tide_ref,
                "tide_twd": tide_twd,
                "tide_cdl": tide_cdl
            })

        except (ValueError, TypeError, KeyError) as error:

            if len(error_messages) < 3:
                error_messages.append(str(error))

    # 如果沒有有效資料，顯示詳細錯誤
    if not records:

        root_children = [
            get_tag_name(child.tag)
            for child in list(root)
        ]

        raise ValueError(
            "找不到有效潮汐資料。"
            f"XML 根節點：{get_tag_name(root.tag)}；"
            f"第一層節點：{root_children}；"
            f"Tide_Item 數量：{tide_item_count}；"
            f"解析錯誤：{error_messages}"
        )

    # 按照時間排序：舊資料在前，最新資料在後
    records.sort(
        key=lambda x: x["time"]
    )

    # 去除重複時間
    unique_records = {}

    for record in records:
        unique_records[record["time"]] = record

    records = list(unique_records.values())

    return records


# ==================================================
# 5. 航道與船舶資料
# ==================================================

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


# ==================================================
# 6. 即時潮汐資訊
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

    current_time = datetime.now()

    data_age = (
        current_time - tide_time
    ).total_seconds() / 60

    if data_age < -5:

        st.warning(
            "資料時間晚於系統時間，請確認資料來源時區。"
        )

    elif data_age > MAX_DATA_AGE_MINUTES:

        st.warning(
            f"潮汐資料可能已過期，"
            f"資料距今約 {data_age:.0f} 分鐘。"
        )

    else:

        st.success("潮汐資料取得成功")


    # ------------------------------------------------
    # 漲潮與退潮判斷
    # ------------------------------------------------

    if len(records) >= 2:

        previous = records[-2]

        difference = (
            latest["tide_ref"] - previous["tide_ref"]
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
    # 顯示潮汐資訊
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
        + tide_time.strftime("%Y-%m-%d %H:%M:%S")
    )

    st.caption(
        f"目前取得 {len(records)} 筆有效潮汐紀錄"
    )

    # 顯示潮位資料來源的其他欄位
    with st.expander("查看潮汐原始數值"):

        st.write(
            "Tide_REF_m：",
            latest["tide_ref"]
        )

        st.write(
            "Tide_TWD_m：",
            latest["tide_twd"]
        )

        st.write(
            "Tide_CDL_m：",
            latest["tide_cdl"]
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
            "因此暫不計算可用總水深及 UKC 安全等級。"
        )

        st.info(
            "潮汐資料已獨立取得。"
            "完成高程基準確認後即可啟用 UKC 計算。"
        )

    elif data_age < -5 or data_age > MAX_DATA_AGE_MINUTES:

        st.error(
            "潮汐資料時間異常或已過期，"
            "暫停 UKC 評估。"
        )

    else:

        # 可用總水深
        available_depth = (
            reference_depth + tide_level
        )

        # UKC 裕度百分比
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

        # 安全等級判斷
        if ukc_margin >= 15:

            st.success(
                "🟢 安全：UKC 裕度達 15% 以上"
            )

        elif ukc_margin >= 10:

            st.warning(
                "🟡 注意：UKC 裕度介於 10% 至 15%"
            )

        else:

            st.error(
                "🔴 危險：UKC 裕度低於 10%"
            )


# ==================================================
# 8. 錯誤處理
# ==================================================

except requests.RequestException as error:

    st.error(
        "目前無法連線至高雄港潮汐資料來源。"
    )

    st.caption(
        f"連線錯誤：{error}"
    )

except ET.ParseError as error:

    st.error(
        "潮汐 XML 格式解析失敗。"
    )

    st.caption(
        f"XML 錯誤：{error}"
    )

except Exception as error:

    st.error(
        "目前無法取得有效潮汐資料。"
    )

    st.caption(
        f"錯誤資訊：{error}"
    )


# ==================================================
# 9. 系統說明
# ==================================================

st.divider()

st.caption(
    "本系統為 Demo 展示用途，"
    "並非正式航行安全或引水決策依據。"
)
