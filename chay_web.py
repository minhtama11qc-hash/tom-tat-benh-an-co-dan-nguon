"""Chạy giao diện nhiều khung: .venv\\Scripts\\python -m streamlit run chay_web.py

Streamlit khai trang là tiếng Anh nên trình duyệt hay tự dịch. Trình dịch sửa thẳng chữ trên trang, làm app hỏng
(lỗi insertBefore, removeChild) và có thể đổi chữ trong bệnh án. Ở đây khai tiếng Việt, không dịch, ngay từ dòng đầu.
"""
import streamlit as st
from starlette.middleware import Middleware


class KhongDich:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        nhan = dict(scope.get("headers", []))
        if scope["type"] != "http" or scope["method"] != "GET" or b"text/html" not in nhan.get(b"accept", b""):
            return await self.app(scope, receive, send)
        # lấy bản đầy đủ, không nén, để sửa được nội dung
        bo = (b"accept-encoding", b"if-none-match", b"if-modified-since", b"range")
        dau, than = None, b""

        async def gui(tin):
            nonlocal dau, than
            if tin["type"] == "http.response.start":
                dau = tin
                return
            if tin["type"] != "http.response.body":
                return await send(tin)
            than += tin.get("body", b"")
            if tin.get("more_body"):
                return
            h = [(k, v) for k, v in dau["headers"] if k.lower() not in (b"content-length", b"etag", b"last-modified")]
            if b"text/html" in dict(dau["headers"]).get(b"content-type", b""):
                than = than.replace(b'<html lang="en">', b'<html lang="vi" translate="no" class="notranslate">', 1)
                than = than.replace(b"<head>", b'<head><meta name="google" content="notranslate" />', 1)
                h.append((b"content-language", b"vi"))
            await send({**dau, "headers": [*h, (b"content-length", str(len(than)).encode())]})
            await send({"type": "http.response.body", "body": than})

        await self.app({**scope, "headers": [x for x in scope["headers"] if x[0] not in bo]}, receive, gui)


app = st.App("app_khung.py", middleware=[Middleware(KhongDich)])
