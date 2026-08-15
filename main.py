import threading
import time
from typing import Optional
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd

app = FastAPI(title="MTL System Fast Lookup API")

# 1. Bật CORS để Giao diện HTML có thể gọi API mà không bị chặn trình duyệt
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 2. Cấu hình Sheet ID và Tên Sheet tra cứu
SPREADSHEET_ID = "11xSlUIGTfrbAW5B2VlsIcCQa87a66IVknRfSCrBALAc"
SHEET_NAME = "ONH"

# Link tải CSV trực tiếp từ Google Sheet (Cần bật quyền "Anyone with link can view" cho Sheet)
CSV_URL = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/gviz/tq?tqx=out:csv&sheet={SHEET_NAME}"

# Biến RAM toàn cục lưu trữ Cache
ONH_CACHE_DF: Optional[pd.DataFrame] = None


def fetch_sheet_data():
    """Đọc dữ liệu Sheet ONH từ dòng 2 (bỏ qua dòng tiêu đề 1) và lưu vào bộ nhớ RAM"""
    global ONH_CACHE_DF
    try:
        print("🔄 [SYSTEM] Đang tải dữ liệu từ Google Sheet vào RAM...")
        # Đọc 4 cột đầu (A, B, C, D) và bỏ qua dòng 1 (skiprows=1)
        df = pd.read_csv(CSV_URL, usecols=[0, 1, 2, 3], skiprows=1, header=None)
        
        # Đặt tên cột chuẩn
        df.columns = ["sku", "sku_name", "qty", "location"]
        
        # Làm sạch và tối ưu kiểu dữ liệu để tìm kiếm tức thì
        df["sku"] = df["sku"].astype(str).str.strip()
        df["sku_clean"] = df["sku"].str.lower()
        df["sku_name"] = df["sku_name"].fillna("").astype(str)
        df["qty"] = df["qty"].fillna(0).astype(str)
        df["location"] = df["location"].fillna("").astype(str)

        ONH_CACHE_DF = df
        print(f"✅ [SYSTEM] Tải thành công {len(df)} dòng dữ liệu vào RAM!")
    except Exception as e:
        print(f"❌ [ERROR] Lỗi khi tải dữ liệu Google Sheet: {e}")


def auto_sync_background(interval_seconds: int = 300):
    """Tự động làm mới cache RAM mỗi 5 phút một lần"""
    while True:
        fetch_sheet_data()
        time.sleep(interval_seconds)


@app.on_event("startup")
def startup_event():
    # Load dữ liệu lần đầu khi bật ứng dụng
    fetch_sheet_data()
    # Chạy luồng ngầm cập nhật lại cache
    thread = threading.Thread(target=auto_sync_background, args=(300,), daemon=True)
    thread.start()


@app.get("/lookup")
def lookup_sku(sku: str = Query("", description="Mã SKU cần tìm")):
    """API Tra cứu SKU cực nhanh"""
    search_sku = sku.strip().lower()

    if not search_sku:
        return {"status": "error", "message": "SKU đang trống."}

    if ONH_CACHE_DF is None or ONH_CACHE_DF.empty:
        return {"status": "error", "message": "Dữ liệu cache chưa sẵn sàng."}

    # Lọc dữ liệu trong RAM (tốc độ < 10ms)
    matched_df = ONH_CACHE_DF[ONH_CACHE_DF["sku_clean"] == search_sku]

    if matched_df.empty:
        return {"status": "not_found", "sku": sku, "data": []}

    # Chuyển đổi kết quả ra dạng mảng [[SKU, Name, Qty, Location]]
    results = matched_df[["sku", "sku_name", "qty", "location"]].values.tolist()

    return {
        "status": "success",
        "sku": sku,
        "totalRows": len(results),
        "data": results
    }


@app.get("/reload")
def force_reload():
    """API ép buộc làm mới dữ liệu RAM thủ công"""
    fetch_sheet_data()
    return {"status": "success", "message": "Đã làm mới dữ liệu trên RAM thành công."}


if __name__ == "__main__":
    import uvicorn
    # Khởi chạy server ở Cổng 8000
    uvicorn.run(app, host="0.0.0.0", port=8000)