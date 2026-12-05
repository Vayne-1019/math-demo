"""「使用說明（影片）」連結：讀環境變數 GUIDE_VIDEO_URL（不動 settings）。沒設定就不顯示。"""
import os

from django import template
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def guide_video_link(css_class=""):
    url = os.environ.get("GUIDE_VIDEO_URL", "").strip()
    if not url.startswith(("https://", "http://")):
        return ""
    return format_html('<a href="{}" target="_blank" rel="noopener" class="{}">使用說明（影片）</a>', url, css_class)
