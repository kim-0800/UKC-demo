
import streamlit as st
import requests
import xml.etree.ElementTree as ET
from datetime import datetime

# =====================================
# 1. 頁面設定
# =====================================

st.set_page_config(
    page_title="高雄港 UKC 動態評估系統",
    page_icon="🚢",
    layout="wide"
)

st.title("🚢 高雄港 UKC 動態評估系統")
st.caption("Kaohsiung Port Under Keel Clearance Demo")

# =====================================
# 2. 航道設定
# =====================================

LOCATIONS = {
    "一港口": 12.5,
    "二港口": 17.6,
    "過港隧道頂": 14.0
}

TIDE_URL = (
    "https://isohe.ihmt.gov.tw/"
    "opendata/Tide?port=KH&format=XML"
)

# 尚未確認潮位與航道水深的垂直基準
# 確認一致後才能改成 True
DATUM_CONFIRMED = False


# =====================================
# 3. 取得潮汐 XML 資料
# =====================================

@st.cache_data(ttl=60)
def get_tide_data():

    response = requests.get(
        TIDE_URL,
        timeout=15
    )

    response.raise_for_status()

    root = ET.fromstring(response.content)

    records = []

    # 尋找每一筆 Tide_Item
    for item in root.iter():

        if item.tag.split("}")[-1] != "Tide_Item":
            continue

        data = {}

        # 讀取 Tide_Item 底下的欄位
        for child in item:

            tag = child.tag.split("}")[-1]

            data[tag] = (
                child.text.strip()
                if child.text
                else None
            )

        try:

            # 時間格式：YYYYMMDDHHMMSS
            date_value = datetime.strptime(
                data["DateTime"],
                "%Y%m%d%H%M%S"
            )

            tide_twd = float(data["Tide_TWD_m"])
            tide_cdl = float(data["Tide_CDL_m"])
            tide_ref = float(data["Tide_REF_m"])

            # 排除 API 無效資料
            if (
                tide_twd == -999
                or tide_cdl == -999
                or tide_ref == -999
            ):
                continue

            records.append({
                "time": date_value,
                "tide_twd": tide_twd,
                "tide_cdl": tide_cdl,
                "tide_ref": tide_ref
            })

        except (KeyError, ValueError, TypeError):
            continue

    if not records:
        raise ValueError(
            "XML 中找不到有效的 Tide_Item 潮汐資料。"
        )

    # 依時間由舊到新排序
    records.sort(
        key=lambda x: x["time"]
    )

    return records


# =====================================
# 4. 船舶與航道設定
# =====================================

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


# =====================================
# 5. 即時潮汐資訊
# =====================================

st.subheader("即時潮汐資訊")

if st.button("🔄 重新取得潮汐資料"):

    get_tide_data.clear()

try:

    records = get_tide_data()

    # 最新一筆資料
    latest = records[-1]

    tide_level = latest["tide_ref"]
    tide_time = latest["time"]

    # =================================
    # 6. 漲潮與退潮判斷
    # =================================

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

    # =================================
    # 7. 顯示潮汐資訊
    # =================================

    st.success("潮汐資料取得成功")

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

    st.divider()

    # =================================
    # 8. UKC 安全評估
    # =================================

    st.subheader("UKC 安全評估")

    if not DATUM_CONFIRMED:

        st.warning(
            "目前尚未確認潮位資料與航道水深圖"
            "使用相同的垂直基準，因此暫不計算"
            "可用總水深及 UKC 安全等級。"
        )

        st.info(
            "目前已成功取得潮汐資料，"
            "待完成高程基準確認後即可啟用 UKC 計算。"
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

        # 安全等級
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


# =====================================
# 9. 錯誤處理
# =====================================

except requests.RequestException:

    st.error(
        "目前無法連線至高雄港潮汐資料來源，"
        "請稍後重新嘗試。"
    )

except Exception as error:

    st.error(
        "目前無法取得有效潮汐資料。"
    )

    st.caption(
        f"錯誤資訊：{error}"
    )


# =====================================
# 10. 系統說明
# =====================================

st.divider()

st.caption(
    "本系統為 Demo 展示用途，"
    "並非正式航行安全或引水決策依據。"
)
