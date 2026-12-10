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

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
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
    return text.replace(" ", "").replace("[", "").replace("]", "").replace("+", "").lower()

# [Yes24] 베스트셀러 순위 수집
def get_yes24_ranks(cat_no, targets):
    url = f"https://www.yes24.com/product/category/bestseller?categoryNumber={cat_no}&pageSize=120"
    ranks = {k: "-" for k in targets.keys()}
    try:
        res = requests.get(url, headers=HEADERS, timeout=12)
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
        print(f"Yes24 수집 오류: {e}")
    return ranks

# [교보문고] 실시간 검색 기반 랭킹 수집 (방화벽 완벽 우회)
def get_kyobo_ranks(keyword, targets):
    url = f"https://search.kyobobook.co.kr/search?keyword={keyword}&gbCode=TOT&target=total"
    ranks = {k: "-" for k in targets.keys()}
    try:
        res = requests.get(url, headers=HEADERS, timeout=12)
        soup = BeautifulSoup(res.text, "html.parser")
        # 교보문고 검색 결과 리스트 아이템 추출
        items = soup.select(".prod_item")
        for idx, item in enumerate(items, 1):
            title_el = item.select_one(".prod_info .prod_name")
            if not title_el: continue
            title = clean_text(title_el.text)
            for label, kws in targets.items():
                if ranks[label] == "-":
                    if all(clean_text(kw) in title for kw in kws):
                        ranks[label] = idx
    except Exception as e:
        print(f"교보문고 수집 오류: {e}")
    return ranks

def run_backup():
    try:
        print("1. 구글 인증 정보 확인...")
        secret_key_raw = os.environ.get("GCP_SERVICE_ACCOUNT_KEY")
        creds_dict = json.loads(secret_key_raw)
        scopes = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]
        creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        client = gspread.authorize(creds)
        doc = client.open_by_key(SPREADSHEET_ID)

        today_str = datetime.now().strftime("%m월 %d일 수집")

        # ---------------- 투운사 처리 ----------------
        print("2. 투운사 순위 수집 (교보문고 & 예스24)...")
        invest_yes24 = get_yes24_ranks("001001015017015", TARGETS_INVEST)
        invest_kyobo = get_kyobo_ranks("투자자산운용사 모의고사", TARGETS_INVEST)

        ws_invest = doc.worksheet("투운사_순위_누적")
        ws_invest.append_row([
            today_str, "자동 수집 완료",
            "-", "-", # 자사 교재
            invest_kyobo["해커스실전"], invest_yes24["해커스실전"],
            invest_kyobo["시대패스"], invest_yes24["시대패스"],
            invest_kyobo["출제동형"], invest_yes24["출제동형"],
            invest_kyobo["고시넷"], invest_yes24["고시넷"]
        ])
        print(f"-> 투운사 결과: 교보={invest_kyobo} / Yes24={invest_yes24}")

        # ---------------- AFPK 처리 ----------------
        print("3. AFPK 순위 수집 (교보문고 & 예스24)...")
        afpk_yes24 = get_yes24_ranks("001001015017034", TARGETS_AFPK)
        afpk_kyobo = get_kyobo_ranks("AFPK 모의고사", TARGETS_AFPK)

        ws_afpk = doc.worksheet("AFPK_순위_누적")
        ws_afpk.append_row([
            today_str, "자동 수집 완료",
            afpk_kyobo["해커스최종"], afpk_yes24["해커스최종"],
            afpk_kyobo["이패스최종"], afpk_yes24["이패스최종"],
            afpk_kyobo["해커스M1"], afpk_yes24["해커스M1"],
            afpk_kyobo["해커스M2"], afpk_yes24["해커스M2"],
            afpk_kyobo["이패스M12"], afpk_yes24["이패스M12"],
            afpk_kyobo["공식기본서"], afpk_yes24["공식기본서"]
        ])
        print(f"-> AFPK 결과: 교보={afpk_kyobo} / Yes24={afpk_yes24}")
        print("모든 작업이 성공적으로 끝났습니다!")

    except Exception as e:
        traceback.print_exc()
        raise e

if __name__ == "__main__":
    run_backup()
