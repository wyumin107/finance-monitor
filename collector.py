import os
import json
import traceback
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials

# -------------------------------------------------------------
# [필수] 본인의 구글 시트 ID를 입력하세요.
SPREADSHEET_ID = "1POBpdHsBVmpijDzfIQy9fXg7BNJoARn-2Ku9eBHOyyQ"
# -------------------------------------------------------------

# 공통 헤더
HEADERS_YES24 = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Referer": "https://www.yes24.com/"
}

HEADERS_KYOBO = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Referer": "https://product.kyobobook.co.kr/category/KOR/3114",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7"
}

# 1. 투자자산운용사 타깃 규칙
TARGETS_INVEST = {
    "해커스실전": ["해커스", "투자자산운용사", "실전"],
    "시대패스": ["시대", "PASSCODE"],
    "출제동형": ["출제동형", "투자자산운용사"],
    "고시넷": ["고시넷", "투자자산운용사"],
}

# 2. AFPK 타깃 규칙
TARGETS_AFPK = {
    "해커스최종": ["해커스", "AFPK", "최종"],
    "이패스최종": ["이패스", "AFPK", "최종"],
    "해커스M1": ["해커스", "AFPK", "모듈1"],
    "해커스M2": ["해커스", "AFPK", "모듈2"],
    "이패스M12": ["이패스", "AFPK", "모듈"],
    "공식기본서": ["한국재무설계협회", "재무설계"]
}

def clean_text(text):
    if not text: return ""
    return text.replace(" ", "").replace("[", "").replace("]", "").replace("+", "").lower()

# [Yes24] 카테고리 베스트셀러 수집 (1~120위)
def get_yes24_ranks(cat_no, targets):
    url = f"https://www.yes24.com/product/category/bestseller?categoryNumber={cat_no}&pageSize=120"
    ranks = {k: "-" for k in targets.keys()}
    try:
        res = requests.get(url, headers=HEADERS_YES24, timeout=12)
        soup = BeautifulSoup(res.text, "html.parser")
        items = soup.select(".itemUnit")
        for idx, item in enumerate(items, 1):
            title_el = item.select_one(".gd_name")
            if not title_el: continue
            title = clean_text(title_el.text)
            for label, kws in targets.items():
                if ranks[label] == "-":
                    if all(clean_text(kw) in title for kw in kws):
                        ranks[label] = idx
    except Exception as e:
        print(f"Yes24({cat_no}) 오류: {e}")
    return ranks

# [교보문고] 취업/수험서 > 경제/금융/회계자격증 베스트셀러 (KOR/3114 상위 100위 직접 추출)
def get_kyobo_category_3114_ranks(targets):
    # 교보문고 브라우저가 호출하는 공식 베스트셀러 데이터 엔드포인트
    url = "https://product.kyobobook.co.kr/api/gw/pdt/category/best"
    params = {
        "page": 1,
        "per": 100,
        "saleCmdtClstCode": "3114"  # 경제/금융/회계자격증 카테고리 코드
    }
    ranks = {k: "-" for k in targets.keys()}
    try:
        res = requests.get(url, headers=HEADERS_KYOBO, params=params, timeout=12)
        if res.status_code == 200:
            data = res.json()
            items = data.get("data", {}).get("bestSellerList", [])
            for idx, item in enumerate(items, 1):
                title = clean_text(item.get("cmdtName", ""))
                for label, kws in targets.items():
                    if ranks[label] == "-":
                        if all(clean_text(kw) in title for kw in kws):
                            ranks[label] = idx
        else:
            print(f"교보문고 응답 상태 코드 이상: {res.status_code}")
    except Exception as e:
        print(f"교보문고(3114) API 오류: {e}")
    return ranks

def run_backup():
    try:
        print("1. 구글 인증 및 스프레드시트 연결...")
        secret_key_raw = os.environ.get("GCP_SERVICE_ACCOUNT_KEY")
        creds_dict = json.loads(secret_key_raw)
        scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        client = gspread.authorize(creds)
        doc = client.open_by_key(SPREADSHEET_ID)

        today_str = datetime.now().strftime("%m월 %d일 수집")

        # ---------------- 2. 교보문고 3114 베스트 100위 1회 조회 ----------------
        print("2. 교보문고 KOR/3114(경제/금융/회계자격증) 베스트셀러 수집...")
        kyobo_invest = get_kyobo_category_3114_ranks(TARGETS_INVEST)
        kyobo_afpk = get_kyobo_category_3114_ranks(TARGETS_AFPK)
        print(f"-> 교보문고 투운사 매칭: {kyobo_invest}")
        print(f"-> 교보문고 AFPK 매칭: {kyobo_afpk}")

        # ---------------- 3. 투운사 시트 기록 ----------------
        print("3. 투자자산운용사 Yes24 수집 및 시트 기록...")
        invest_yes24 = get_yes24_ranks("001001015017015", TARGETS_INVEST)
        ws_invest = doc.worksheet("투운사_순위_누적")
        ws_invest.append_row([
            today_str, "자동 수집 완료",
            "-", "-", # 자사 교재
            kyobo_invest["해커스실전"], invest_yes24["해커스실전"],
            kyobo_invest["시대패스"], invest_yes24["시대패스"],
            kyobo_invest["출제동형"], invest_yes24["출제동형"],
            kyobo_invest["고시넷"], invest_yes24["고시넷"]
        ])
        print("-> 투운사 기록 완료!")

        # ---------------- 4. AFPK 시트 기록 ----------------
        print("4. AFPK Yes24 수집 및 시트 기록...")
        afpk_yes24 = get_yes24_ranks("001001015017034", TARGETS_AFPK)
        ws_afpk = doc.worksheet("AFPK_순위_누적")
        ws_afpk.append_row([
            today_str, "자동 수집 완료",
            kyobo_afpk["해커스최종"], afpk_yes24["해커스최종"],
            kyobo_afpk["이패스최종"], afpk_yes24["이패스최종"],
            kyobo_afpk["해커스M1"], afpk_yes24["해커스M1"],
            kyobo_afpk["해커스M2"], afpk_yes24["해커스M2"],
            kyobo_afpk["이패스M12"], afpk_yes24["이패스M12"],
            kyobo_afpk["공식기본서"], afpk_yes24["공식기본서"]
        ])
        print("-> AFPK 기록 완료!")
        print("모든 수집 및 시트 누적 기록이 완료되었습니다!")

    except Exception as e:
        traceback.print_exc()
        raise e

if __name__ == "__main__":
    run_backup()
