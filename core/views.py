from django.shortcuts import render


def home(request):
    """首頁（B6 之後會改內容）。"""
    return render(request, "core/home.html")
