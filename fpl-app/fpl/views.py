""" Module for Application views """

from django.shortcuts import render


def denied_page(request):
    return render(request, 'denied-page.html')

def server_error(request):
    return render(request, 'server-error.html', status=500)
