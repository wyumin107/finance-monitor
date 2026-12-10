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

# 공통 헤더 (서점 방화벽 우회)
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.google.com/"
}

# 1. 투자자산운용사 타깃 규칙
TARGETS_INVEST = {
    "해커스실전": ["해커스", "투자자산운용사", "실전"],
    "시대패스": ["시대", "PASSCODE"],
    "출제동형": ["출제동형", "투자자산운용사"],
    "고시넷": ["고시넷", "투자자산운용사"],
}

# 2. AFPK 타깃 규칙 (실제 판매되는 다양한 상품명 포용)
TARGETS_AFPK = {
    "해커스최종": ["해커스", "AFPK", "모의고사"],
    "이패스최종": ["이패스", "AFPK", "모의고사"],
    "해커스M1": ["해커스", "AFPK", "모듈1"],
    "해커스M2": ["해커스", "AFPK", "모듈2"],
    "이패스M12": ["이패스", "AFPK", "모듈"],
    "공식기본서": ["한국재무설계협회", "재무설계"]
}

def clean_text(text):
    return text.replace(" ", "").replace("[", "").replace("]", "").replace("+", "").lower()

# 예스24 베스트셀러 크롤러 (주간 베스트 1~120위 기준)
def get_yes24_ranks(cat_no, targets):
    url = f"https://www.yes24.com/product/category/bestseller?categoryNumber={cat_no}&pageSize=120"
    ranks = {k: "-" for k in targets.keys()}
    try:
        res = requests.get(url, headers=HEADERS, timeout=10)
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
        print(f"Yes24 에러: {e}")
    return ranks

# 교보문고 베스트셀러 크롤러 (HTML 파싱 방식)
def get_kyobo_ranks(cat_code, targets):
    url = f"https://product.kyobobook.co.kr/category/KOR/{cat_code}#?page=1&type=all&per=100&sort=sel"
    # 교보문고 공식 상품 리스트 API 직접 호출
    api_url = f"https://product.kyobobook.co.kr/api/gw/pdt/category/best?page=1&per=100&saleCmdtClstCode={cat_code}"
    ranks = {k: "-" for k in targets.keys()}
    try:
        res = requests.get(api_url, headers=HEADERS, timeout=10)
        if res.status_code == 200:
            data = res.json()
            items = data.get("data", {}).get("bestSellerList", [])
            for idx, item in enumerate(items, 1):
                title = clean_text(item.get("cmdtName", ""))
                for label, kws in targets.items():
                    if ranks[label] == "-":
                        if all(clean_text(kw) in title for kw in kws):
                            ranks[label] = idx
    except Exception as e:
        print(f"교보문고 API 에러: {e}")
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
        print("2. 투운사 순위 수집 중...")
        invest_yes24 = get_yes24_ranks("001001015017015", TARGETS_INVEST)
        invest_kyobo = get_kyobo_ranks("311401", TARGETS_INVEST) # 311401: 투자자산운용사 세부 카테고리
        if all(v == "-" for v in invest_kyobo.values()):
            invest_kyobo = get_kyobo_ranks("3114", TARGETS_INVEST) # 보조 카테고리

        ws_invest = doc.worksheet("투운사_순위_누적")
        ws_invest.append_row([
            today_str, "자동 수집 완료",
            "-", "-", # 자사 교재
            invest_kyobo["해커스실전"], invest_yes24["해커스실전"],
            invest_kyobo["시대패스"], invest_yes24["시대패스"],
            invest_kyobo["출제동형"], invest_yes24["출제동형"],
            invest_kyobo["고시넷"], invest_yes24["고시넷"]
        ])
        print(f"-> 투운사 완료: 교보={invest_kyobo} / Yes24={invest_yes24}")

        # ---------------- AFPK 처리 ----------------
        print("3. AFPK 순위 수집 중...")
        afpk_yes24 = get_yes24_ranks("001001015017034", TARGETS_AFPK)
        afpk_kyobo = get_kyobo_ranks("311405", TARGETS_AFPK) # 311405: 금융/FP 세부 카테고리
        if all(v == "-" for v in afpk_kyobo.values()):
            afpk_kyobo = get_kyobo_ranks("3114", TARGETS_AFPK) # 보조 카테고리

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
        print(f"-> AFPK 완료: 교보={afpk_kyobo} / Yes24={afpk_yes24}")
        print("모든 수집 및 누적 기록이 완료되었습니다!")

    except Exception as e:
        traceback.print_exc()
        raise e

if __name__ == "__main__":
    run_backup()
