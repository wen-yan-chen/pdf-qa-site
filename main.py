import os
import json
from pathlib import Path
import fitz  # PyMuPDF
from fastapi import FastAPI, UploadFile, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import requests

# -----------------------
# 配置
# -----------------------
UPLOAD_DIR = "pdfs"
os.makedirs(UPLOAD_DIR, exist_ok=True)

HISTORY_FILE = Path("pdf_history.json")

API_URL = "https://api.siliconflow.cn/v1/chat/completions"   # DeepSeek V4 Flash 接口
API_KEY = "sk-vawpxmamfbvxmktnmucejqmrnloztkvpgmzdqxpjvalcoyxn"  # 你的密钥

# -----------------------
# FastAPI 实例
# -----------------------
app = FastAPI()

# -----------------------
# 允许 CORS，解决浏览器 405/跨域
# -----------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 本地开发可以用 *
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------
# 初始化 JSON 文件（包含学号）
# -----------------------
if not HISTORY_FILE.exists() or HISTORY_FILE.read_text().strip() == "":
    data = {"student_id": "20240264", "recent_pdfs": []}
    HISTORY_FILE.write_text(json.dumps(data, indent=4))

# -----------------------
# PDF 处理函数
# -----------------------
def extract_pdf_structure(file_path):
    doc = fitz.open(file_path)
    toc = doc.get_toc()
    text = ""
    for page in doc:
        text += page.get_text()
    return toc, text

# -----------------------
# PDF 历史管理
# -----------------------
def save_pdf_record(pdf_name):
    history = {"student_id": "20240264", "recent_pdfs": []}
    if HISTORY_FILE.exists() and HISTORY_FILE.read_text().strip():
        history = json.loads(HISTORY_FILE.read_text())
    history["recent_pdfs"].insert(0, pdf_name)
    history["recent_pdfs"] = history["recent_pdfs"][:10]
    HISTORY_FILE.write_text(json.dumps(history, indent=4))

def get_recent_pdfs():
    if HISTORY_FILE.exists() and HISTORY_FILE.read_text().strip():
        history = json.loads(HISTORY_FILE.read_text())
        return history.get("recent_pdfs", [])
    return []

# -----------------------
# 调用 DeepSeek API
# -----------------------
def ask_pdf_question(pdf_text, question):

    prompt = f"""
    请根据下面PDF文献内容回答问题。

    文献内容：
    {pdf_text[:12000]}

    用户问题：
    {question}
    """

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json"
    }

    data = {
        "model": "deepseek-ai/DeepSeek-V3",
        "messages": [
            {
                "role": "system",
                "content": "你是一个专业的PDF文献分析助手"
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.7,
        "max_tokens": 1024
    }

    response = requests.post(
        API_URL,
        headers=headers,
        json=data,
        timeout=60
    )

    result = response.json()

    print("API返回：", result)

    if "choices" in result:
        return result["choices"][0]["message"]["content"]

    elif "message" in result:
        return "API错误：" + str(result["message"])

    else:
        return "API返回异常：" + str(result)
# -----------------------
# FastAPI 接口
# -----------------------
@app.post("/upload_pdf/")
async def upload_pdf(file: UploadFile):
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    with open(file_path, "wb") as f:
        f.write(await file.read())
    toc, text = extract_pdf_structure(file_path)
    save_pdf_record(file.filename)
    return {"toc": toc, "message": "上传成功", "text_preview": text[:2000]}  # 返回前2000字符给前端显示

@app.post("/ask/")
async def ask_question(pdf_name: str = Form(...), question: str = Form(...)):
    recent = get_recent_pdfs()
    if pdf_name not in recent:
        return {"error": "PDF未找到"}
    file_path = os.path.join(UPLOAD_DIR, pdf_name)
    _, text = extract_pdf_structure(file_path)
    answer = ask_pdf_question(text, question)
    return {"answer": answer}

@app.get("/recent_pdfs/")
async def recent_pdfs():
    return {"recent": get_recent_pdfs()}

# -----------------------
# 静态文件支持（前端网页）
# -----------------------
app.mount("/", StaticFiles(directory=".", html=True), name="static")