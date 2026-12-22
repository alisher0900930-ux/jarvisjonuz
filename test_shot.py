import os
import sys
import ctypes
import struct
from PIL import Image

def take_win32_screenshot(save_path: str = None) -> str:
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass

    width = user32.GetSystemMetrics(0)
    height = user32.GetSystemMetrics(1)

    hdesktop = user32.GetDesktopWindow()
    desktop_dc = user32.GetWindowDC(hdesktop)
    img_dc = gdi32.CreateCompatibleDC(desktop_dc)
    mem_bitmap = gdi32.CreateCompatibleBitmap(desktop_dc, width, height)
    gdi32.SelectObject(img_dc, mem_bitmap)

    # Copy screen
    gdi32.BitBlt(img_dc, 0, 0, width, height, desktop_dc, 0, 0, 0x00CC0020 | 0x40000000)

    # 40 bytes BITMAPINFOHEADER
    # DWORD biSize; LONG biWidth; LONG biHeight; WORD biPlanes; WORD biBitCount;
    # DWORD biCompression; DWORD biSizeImage; LONG biXPelsPerMeter; LONG biYPelsPerMeter;
    # DWORD biClrUsed; DWORD biClrImportant;
    bmpinfo = bytearray(40)
    struct.pack_into('<IiiHHIiiiII', bmpinfo, 0, 40, width, -height, 1, 32, 0, width * height * 4, 0, 0, 0, 0)

    buffer = (ctypes.c_char * (width * height * 4))()
    gdi32.GetDIBits(desktop_dc, mem_bitmap, 0, height, buffer, bytes(bmpinfo), 0)

    gdi32.DeleteObject(mem_bitmap)
    gdi32.DeleteDC(img_dc)
    user32.ReleaseDC(hdesktop, desktop_dc)

    img = Image.frombuffer('RGBA', (width, height), buffer, 'raw', 'BGRA', 0, 1)
    img = img.convert('RGB')

    if not save_path:
        save_path = os.path.join(os.path.dirname(__file__), "screenshot_win32.png")
    
    img.save(save_path)
    print(f"SCREENSHOT OK: {save_path} ({width}x{height})")
    return save_path

if __name__ == "__main__":
    take_win32_screenshot()
