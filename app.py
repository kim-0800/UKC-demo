
import streamlit as st
import requests
import xml.etree.ElementTree as ET

from datetime import datetime
from zoneinfo import ZoneInfo
from statistics import mean


# =====================================================
# 1. 頁面設定
# =====================================================

st.set_page_config(
    page_title="高雄港 UKC 動態評估系統",
    page_icon="🚢",
    layout="wide"
)

TW = ZoneInfo("Asia/Taipei")

st.title("🚢 高雄港 UKC 動態評估系統")
st.caption("Kaohsiung Port Dynamic UKC Assessment")


# =====================================================
# 2. 系統設定
# =====================================================

TIDE_URL = (
    "https://isohe.ihmt.gov.tw/"
    "opendata/Tide?port=KH&format=XML"
)

# 三個評估位置的 Demo 參考水深
LOCATIONS = {
    "一港口": 12.5,
    "二港口": 17.6,
    "過港隧道頂": 14.0
}

# 使用最近幾筆資料推算潮位
TREND_SAMPLE_COUNT = 5

# 最多只允許向未來推算 15 分鐘
MAX_EXTRAPOLATION_MINUTES = 15

# 資料時間容許誤差
MAX_FUTURE_MINUTES = 5

# 注意：
# 目前尚未完成航道水深與潮位垂直基準的正式核對。
# 下方水深為 Demo 推算值，不可作為正式航行決策依據。


# =====================================================
# 3. XML 標籤處理
# =====================================================

def get_tag_name(tag):
    """去除 XML namespace。"""
    return tag.split("}")[-1].strip()


# =====================================================
# 4. 讀取潮汐 XML
# =====================================================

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
    item_count = 0
    errors = []

    for item in root.iter():

        if get_tag_name(item.tag) != "Tide_Item":
            continue

        item_count += 1

        data = {}

        for child in list(item):

            name = get_tag_name(child.tag)

            value = (
                child.text.strip()
                if child.text
                else ""
            )

            data[name] = value

        try:

            date_text = data.get("DateTime")

            tide_text = data.get("Tide_REF_m")

            if not date_text or not tide_text:
                continue

            # XML 時間視為台灣當地時間
            date_value = datetime.strptime(
                date_text,
                "%Y%m%d%H%M%S"
            ).replace(tzinfo=TW)

            tide_value = float(tide_text)

            # 排除無效值
            if tide_value == -999:
                continue

            records.append({
                "time": date_value,
                "tide": tide_value
            })

        except (ValueError, TypeError) as error:

            if len(errors) < 3:
                errors.append(str(error))

    if not records:

        raise ValueError(
            f"找不到有效潮汐資料。"
            f"Tide_Item 數量：{item_count}；"
            f"解析錯誤：{errors}"
        )

    # 依時間排序
    records.sort(
        key=lambda x: x["time"]
    )

    # 移除重複時間
    unique_records = {}

    for record in records:
        unique_records[record["time"]] = record

    records = list(unique_records.values())

    return records


# =====================================================
# 5. 潮位變化率及目前潮高推算
# =====================================================

def estimate_current_tide(records, now):

    latest = records[-1]

    latest_time = latest["time"]
    latest_tide = latest["tide"]

    # 計算最新資料距離現在的分鐘數
    elapsed_minutes = (
        now - latest_time
    ).total_seconds() / 60

    # 時間異常檢查
    if elapsed_minutes < -MAX_FUTURE_MINUTES:

        raise ValueError(
            "潮汐資料時間晚於目前時間，"
            "請檢查資料來源時間。"
        )

    if elapsed_minutes < 0:
        elapsed_minutes = 0

    # 資料過舊，不進行推算
    if elapsed_minutes > MAX_EXTRAPOLATION_MINUTES:

        raise ValueError(
            f"最新潮汐資料已經過了 "
            f"{elapsed_minutes:.1f} 分鐘，"
            "超過推算時間限制，暫停推算。"
        )

    # 取得最近五筆資料
    recent = records[-TREND_SAMPLE_COUNT:]

    if len(recent) < 2:

        raise ValueError(
            "有效潮汐紀錄不足，無法推算潮位變化率。"
        )

    # 以最新資料時間為基準，計算各筆時間差
    base_time = latest_time

    x_values = []
    y_values = []

    for record in recent:

        minutes = (
            record["time"] - base_time
        ).total_seconds() / 60

        x_values.append(minutes)
        y_values.append(record["tide"])

    # 線性迴歸計算變化率
    x_mean = mean(x_values)
    y_mean = mean(y_values)

    denominator = sum(
        (x - x_mean) ** 2
        for x in x_values
    )

    if denominator == 0:

        raise ValueError(
            "潮汐紀錄時間重複，無法計算變化率。"
        )

    slope = sum(
        (x - x_mean) * (y - y_mean)
        for x, y in zip(x_values, y_values)
    ) / denominator

    # 單位：公尺／分鐘
    rate = slope

    # 推算目前潮高
    estimated_tide = (
        latest_tide + rate * elapsed_minutes
    )

    # 判斷漲潮或退潮
    if rate > 0.001:

        tide_status = "漲潮中"

    elif rate < -0.001:

        tide_status = "退潮中"

    else:

        tide_status = "潮位變化不明顯"

    return {
        "latest_tide": latest_tide,
        "latest_time": latest_time,
        "estimated_tide": estimated_tide,
        "rate": rate,
        "elapsed": elapsed_minutes,
        "status": tide_status
    }


# =====================================================
# 6. 船舶及航道設定
# =====================================================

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


# =====================================================
# 7. 潮汐資料取得
# =====================================================

st.subheader("🌊 即時潮汐與水深資訊")

if st.button("🔄 重新取得潮汐資料"):

    get_tide_data.clear()

try:

    records = get_tide_data()

    now = datetime.now(TW)

    result = estimate_current_tide(
        records,
        now
    )

    latest_tide = result["latest_tide"]

    estimated_tide = result["estimated_tide"]

    tide_status = result["status"]

    # =================================================
    # 8. 推算目前水深
    # =================================================

    # Demo 計算：
    # 參考水深 + 推算潮高
    current_depth = (
        reference_depth + estimated_tide
    )

    # 船舶剩餘淨空
    ukc = current_depth - draft

    # UKC 裕度百分比
    ukc_margin = (
        ukc / draft
    ) * 100

    # =================================================
        
    # 9. 依照 UKC 裕度決定顏色
    # =================================================

    if ukc_margin >= 15:
        depth_bg = "#EAF7EE"
        depth_color = "#168044"
        safety_text = "🟢 安全"

    elif ukc_margin >= 10:
        depth_bg = "#FFF6DF"
        depth_color = "#B7791F"
        safety_text = "🟡 注意"

    else:
        depth_bg = "#FDECEC"
        depth_color = "#C62828"
        safety_text = "🔴 危險"

    # 顯示目前推算水深
    st.markdown("### 目前推算水深")

    st.markdown(
        f"""
        <div style="
            background-color: {depth_bg};
            padding: 25px;
            border-radius: 15px;
            text-align: center;
            margin-bottom: 15px;
        ">
            <div style="
                color: {depth_color};
                font-size: 18px;
            ">
                CURRENT WATER DEPTH
            </div>

            <div style="
                color: {depth_color};
                font-size: 48px;
                font-weight: bold;
            ">
                {current_depth:.2f} m
            </div>

            <div style="
                color: {depth_color};
                font-size: 16px;
            ">
                {safety_text}
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )

    # 10. 顯示詳細資訊
    # =================================================

    col1, col2 = st.columns(2)

    with col1:

        st.metric(
            "目前推算潮高",
            f"{estimated_tide:.3f} m"
        )

        st.metric(
            "航道參考水深",
            f"{reference_depth:.2f} m"
        )

    with col2:

        st.metric(
            "船舶吃水",
            f"{draft:.2f} m"
        )

        st.metric(
            "剩餘淨空 UKC",
            f"{ukc:.2f} m"
        )

    st.divider()

    # =================================================
    # 11. 潮汐變化資訊
    # =================================================

    st.subheader("潮汐變化資訊")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "潮汐狀態",
        tide_status
    )

    col2.metric(
        "潮位變化率",
        f"{result['rate'] * 60:.3f} m/hr"
    )

    col3.metric(
        "推算時間差",
        f"{result['elapsed']:.1f} 分鐘"
    )

    st.caption(
        "API 最新觀測時間："
        + result["latest_time"].strftime(
            "%Y-%m-%d %H:%M:%S"
        )
    )

    st.caption(
        f"API 最新觀測潮位：{latest_tide:.3f} m"
    )

    st.caption(
        f"目前系統時間：{now.strftime('%Y-%m-%d %H:%M:%S')}"
    )

    st.caption(
        f"目前使用最近 {min(len(records), TREND_SAMPLE_COUNT)} "
        "筆潮汐資料進行線性趨勢推算。"
    )

    st.divider()

    # =================================================
    # 12. UKC 裕度顯示
    # =================================================

    st.subheader("UKC 裕度評估")

    st.metric(
        "UKC 裕度",
        f"{ukc_margin:.1f}%"
    )

    if ukc_margin >= 15:

        st.success(
            "🟢 Demo 指標：UKC 裕度達 15% 以上"
        )

    elif ukc_margin >= 10:

        st.warning(
            "🟡 Demo 指標：UKC 裕度介於 10% 至 15%"
        )

    else:

        st.error(
            "🔴 Demo 指標：UKC 裕度低於 10%"
        )

    # =================================================
    # 13. 原始資料
    # =================================================

    with st.expander("查看最近潮汐觀測紀錄"):

        for record in reversed(records[-10:]):

            st.write(
                record["time"].strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "｜",
                f"{record['tide']:.3f} m"
            )

    # =================================================
    # 14. 高程基準提醒
    # =================================================

    st.warning(
        "注意：目前水深使用 Demo 參考水深與 "
        "Tide_REF_m 相加推算。"
        "航道水深圖與潮位資料的垂直基準"
        "尚未完成正式核對，因此結果僅供展示，"
        "不可作為正式航行或引水決策依據。"
    )


# =====================================================
# 15. 錯誤處理
# =====================================================

except requests.RequestException as error:

    st.error(
        "無法連線至高雄港潮汐資料來源。"
    )

    st.caption(str(error))

except ET.ParseError as error:

    st.error(
        "潮汐 XML 格式解析失敗。"
    )

    st.caption(str(error))

except Exception as error:

    st.error(
        "目前無法完成潮高及水深推算。"
    )

    st.caption(str(error))


# =====================================================
# 16. 系統說明
# =====================================================

st.divider()

st.caption(
    "高雄港 UKC 動態評估系統 Demo｜"
    "本系統推算結果僅供研究與展示用途，"
    "不作為正式航行安全依據。"
)
