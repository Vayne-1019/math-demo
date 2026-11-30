import io

import qrcode
import qrcode.image.svg
from django import template
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter
def qr_svg(url):
    """伺服端產生 QR Code（SVG）。內容只有影片網址，不含任何學生資料。"""
    img = qrcode.make(str(url), image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    buf = io.BytesIO()
    img.save(buf)
    svg = buf.getvalue().decode("utf-8")
    return mark_safe(svg[svg.index("<svg"):])  # 去掉 XML 宣告；內容由套件產生，非使用者輸入
