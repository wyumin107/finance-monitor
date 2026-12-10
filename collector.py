import os
import json
import traceback
import requests
from bs4 import BeautifulSoup
from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials

# -------------------------------------------------------------
# [필수 설정] 여기에 아까 복사한 내 구글 시트 주소창의 ID를 붙여넣으세요!
SPREADSHEET_ID = "1POBpdHsBVmpijDzfIQy9fXg7BNJoARn-2Ku9eBHOyyQ"
# -------------------------------------------------------------

TARGETS_INVEST = {
    "해커스실전": ["해커스", "투자자산운용사", "실전동형"],
    "시대패스": ["PASSCODE", "투자자산운용사"],
    "출제동형": ["출제동형", "투자자산운용사"],
    "고시넷": ["고시넷", "투자자산운용사"],
}

TARGETS_AFPK = {
    "해커스최종": ["해커스", "AFPK", "최종실전"],
    "이패스최종": ["이패스", "AFPK", "최종실전"],
    "해커스M1": ["해커스", "AFPK", "핵심문제집", "모듈1"],
    "해커스M2": ["해커스", "AFPK", "핵심문제집", "모듈2"],
}

def get_yes24_rank(cat_no, targets):
    url = f"https://www.yes24.com/product/category/bestseller?categoryNumber={cat_no}&pageSize=40"
    res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"})
    soup = BeautifulSoup(res.text, "html.parser")
    items = soup.select(".itemUnit")
    
    ranks = {k: "-" for k in targets.keys()}
    for idx, item in enumerate(items, 1):
        title_el = item.select_one(".gd_name")
        if not title_el: continue
        title = title_el.text.strip()
        for label, kws in targets.items():
            if all(kw in title for kw in kws) and ranks[label] == "-":
                ranks[label] = idx
    return ranks

def run_backup():
    try:
        print("1. 구글 인증 정보 확인 중...")
        secret_key_raw = os.environ.get("GCP_SERVICE_ACCOUNT_KEY")
        if not secret_key_raw:
            raise ValueError("GCP_SERVICE_ACCOUNT_KEY 비밀키가 비어있습니다. Settings를 확인하세요.")
        
        creds_dict = json.loads(secret_key_raw)
        scopes = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive"
        ]
        creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        client = gspread.authorize(creds)
        print("-> 구글 인증 성공!")

        print("2. 구글 시트 열기 시도 중...")
        doc = client.open_by_key(SPREADSHEET_ID)
        print(f"-> 시트 열기 성공! (문서명: {doc.title})")

        today_str = datetime.now().strftime("%m월 %d일 수집")

        print("3. 투자자산운용사 순위 수집 중...")
        invest_ranks = get_yes24_rank("001001015017015", TARGETS_INVEST)
        ws_invest = doc.worksheet("투운사_순위_누적")
        ws_invest.append_row([
            today_str, "자동 수집 완료", 
            "-", invest_ranks["해커스실전"], 
            "-", invest_ranks["시대패스"], 
            "-", invest_ranks["출제동형"], 
            "-", invest_ranks["고시넷"]
        ])
        print("-> 투운사 탭 기록 완료!")

        print("4. AFPK 순위 수집 중...")
        afpk_ranks = get_yes24_rank("001001015017034", TARGETS_AFPK)
        ws_afpk = doc.worksheet("AFPK_순위_누적")
        ws_afpk.append_row([
            today_str, "자동 수집 완료", 
            "-", afpk_ranks["해커스최종"], 
            "-", afpk_ranks["이패스최종"], 
            "-", afpk_ranks["해커스M1"], 
            "-", afpk_ranks["해커스M2"]
        ])
        print("-> AFPK 탭 기록 완료!")
        print("모든 작업이 완벽하게 끝났습니다!")

    except Exception as e:
        print("\n[오류 발생 상세 내역]")
        traceback.print_exc()
        raise e

if __name__ == "__main__":
    run_backup()
