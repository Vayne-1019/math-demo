from videos.views import landing


def home(request):
    """首頁：B6 的展示入口頁（測試帳號、進入學生端／教師端、WebChat 嵌入）。"""
    return landing(request)
