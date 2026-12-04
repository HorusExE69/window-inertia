#!/usr/bin/python3
"""Inertie des fenêtres sous X11 : une fenêtre lâchée en plein mouvement continue de glisser."""
import ctypes as C
import math
import time

# --- Réglages -------------------------------------------------------------
FRICTION = 4.0      # décroissance de la vitesse par seconde (plus haut = s'arrête plus vite)
SAMPLE_WINDOW = 0.08  # on mesure la vitesse sur les 80 dernières ms du drag
STALE = 0.06        # fenêtre immobile depuis 60 ms avant le lâcher : pas d'inertie
MIN_SPEED = 300     # px/s minimum pour déclencher le glissement
STOP_SPEED = 25     # px/s en dessous duquel on s'arrête
MAX_SPEED = 6000    # px/s plafond
BOUNCE = 0.45       # vitesse conservée en rebondissant sur un bord (0 = arrêt net)
POLL_HZ = 120
# --------------------------------------------------------------------------

X = C.cdll.LoadLibrary("libX11.so.6")
Window = Atom = C.c_ulong
X.XOpenDisplay.restype = C.c_void_p
X.XOpenDisplay.argtypes = [C.c_char_p]
X.XDefaultRootWindow.restype = Window
X.XDefaultRootWindow.argtypes = [C.c_void_p]
X.XInternAtom.restype = Atom
X.XInternAtom.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
X.XQueryPointer.argtypes = [C.c_void_p, Window, C.POINTER(Window), C.POINTER(Window),
                            C.POINTER(C.c_int), C.POINTER(C.c_int), C.POINTER(C.c_int),
                            C.POINTER(C.c_int), C.POINTER(C.c_uint)]
X.XGetWindowProperty.argtypes = [C.c_void_p, Window, Atom, C.c_long, C.c_long, C.c_int, Atom,
                                 C.POINTER(Atom), C.POINTER(C.c_int), C.POINTER(C.c_ulong),
                                 C.POINTER(C.c_ulong), C.POINTER(C.c_void_p)]
X.XGetGeometry.argtypes = [C.c_void_p, Window, C.POINTER(Window), C.POINTER(C.c_int),
                           C.POINTER(C.c_int), C.POINTER(C.c_uint), C.POINTER(C.c_uint),
                           C.POINTER(C.c_uint), C.POINTER(C.c_uint)]
X.XTranslateCoordinates.argtypes = [C.c_void_p, Window, Window, C.c_int, C.c_int,
                                    C.POINTER(C.c_int), C.POINTER(C.c_int), C.POINTER(Window)]
X.XFree.argtypes = [C.c_void_p]
X.XFlush.argtypes = [C.c_void_p]


class XClientMessageEvent(C.Structure):
    _fields_ = [("type", C.c_int), ("serial", C.c_ulong), ("send_event", C.c_int),
                ("display", C.c_void_p), ("window", Window), ("message_type", Atom),
                ("format", C.c_int), ("l", C.c_long * 5)]


class XEvent(C.Union):
    _fields_ = [("xclient", XClientMessageEvent), ("pad", C.c_long * 24)]


X.XSendEvent.argtypes = [C.c_void_p, Window, C.c_int, C.c_long, C.POINTER(XEvent)]

ERRHANDLER = C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_void_p)
_ignore_errors = ERRHANDLER(lambda d, e: 0)  # fenêtres qui disparaissent : on ignore
X.XSetErrorHandler.argtypes = [ERRHANDLER]
X.XSetErrorHandler(_ignore_errors)

dpy = X.XOpenDisplay(None)
if not dpy:
    raise SystemExit("window-inertia : impossible d'ouvrir le display X11")
root = X.XDefaultRootWindow(dpy)
A = lambda n: X.XInternAtom(dpy, n.encode(), 0)
NET_ACTIVE, NET_WORKAREA, NET_STATE = A("_NET_ACTIVE_WINDOW"), A("_NET_WORKAREA"), A("_NET_WM_STATE")
NET_MOVERESIZE, GTK_EXTENTS = A("_NET_MOVERESIZE_WINDOW"), A("_GTK_FRAME_EXTENTS")
MAX_V, MAX_H = A("_NET_WM_STATE_MAXIMIZED_VERT"), A("_NET_WM_STATE_MAXIMIZED_HORZ")
FULLSCREEN = A("_NET_WM_STATE_FULLSCREEN")
BUTTON1 = 1 << 8


def prop_longs(win, atom, n=64):
    t, f, nitems, after, data = Atom(), C.c_int(), C.c_ulong(), C.c_ulong(), C.c_void_p()
    if X.XGetWindowProperty(dpy, win, atom, 0, n, 0, 0, C.byref(t), C.byref(f),
                            C.byref(nitems), C.byref(after), C.byref(data)) != 0 or not data:
        return []
    out = list(C.cast(data, C.POINTER(C.c_long))[:nitems.value]) if f.value == 32 else []
    X.XFree(data)
    return out


def button1_down():
    r, c = Window(), Window()
    rx, ry, wx, wy, m = C.c_int(), C.c_int(), C.c_int(), C.c_int(), C.c_uint()
    X.XQueryPointer(dpy, root, C.byref(r), C.byref(c), C.byref(rx), C.byref(ry),
                    C.byref(wx), C.byref(wy), C.byref(m))
    return bool(m.value & BUTTON1)


def active_window():
    v = prop_longs(root, NET_ACTIVE, 1)
    return v[0] & 0xFFFFFFFF if v else 0


def geometry(win):
    """Position (coin haut-gauche de la zone client, coords racine) et taille."""
    r = Window()
    x, y, w, h, b, d = C.c_int(), C.c_int(), C.c_uint(), C.c_uint(), C.c_uint(), C.c_uint()
    if not X.XGetGeometry(dpy, win, C.byref(r), C.byref(x), C.byref(y), C.byref(w),
                          C.byref(h), C.byref(b), C.byref(d)):
        return None
    rx, ry, ch = C.c_int(), C.c_int(), Window()
    if not X.XTranslateCoordinates(dpy, win, root, 0, 0, C.byref(rx), C.byref(ry), C.byref(ch)):
        return None
    return rx.value, ry.value, w.value, h.value


def is_maxed(win):
    st = prop_longs(win, NET_STATE)
    return MAX_V in st or MAX_H in st or FULLSCREEN in st


def move(win, x, y):
    ev = XEvent()
    ev.xclient.type = 33  # ClientMessage
    ev.xclient.window = win
    ev.xclient.message_type = NET_MOVERESIZE
    ev.xclient.format = 32
    # gravité Static (10) : x,y = coin de la zone client ; bits 8/9 = x/y fournis ; bits 12+ = source "pager"
    ev.xclient.l[0] = 10 | (1 << 8) | (1 << 9) | (2 << 12)
    ev.xclient.l[1], ev.xclient.l[2] = int(x), int(y)
    X.XSendEvent(dpy, root, 0, (1 << 19) | (1 << 20), C.byref(ev))
    X.XFlush(dpy)


def bounds():
    wa = prop_longs(root, NET_WORKAREA, 4)
    return wa[:4] if len(wa) >= 4 else None


def glide(win, vx, vy):
    g = geometry(win)
    if not g:
        return
    x, y, w, h = g
    ext = prop_longs(win, GTK_EXTENTS, 4)  # ombres des fenêtres GTK (CSD)
    el, er, et, eb = (ext + [0, 0, 0, 0])[:4]
    last = time.monotonic()
    while True:
        time.sleep(1 / POLL_HZ)
        if button1_down():  # on la rattrape
            return
        t = time.monotonic()
        dt = min(t - last, 0.05)
        last = t
        k = math.exp(-FRICTION * dt)
        vx, vy = vx * k, vy * k
        x, y = x + vx * dt, y + vy * dt
        b = bounds()
        if b:
            bx, by, bw, bh = b
            lo_x, hi_x = bx - el, bx + bw - w + er
            lo_y, hi_y = by - et, by + bh - h + eb
            if lo_x <= hi_x:
                if x < lo_x: x, vx = lo_x, -vx * BOUNCE
                elif x > hi_x: x, vx = hi_x, -vx * BOUNCE
            if lo_y <= hi_y:
                if y < lo_y: y, vy = lo_y, -vy * BOUNCE
                elif y > hi_y: y, vy = hi_y, -vy * BOUNCE
        move(win, round(x), round(y))
        if math.hypot(vx, vy) < STOP_SPEED:
            return


def main():
    was_down = False
    samples = []  # (t, x, y) de la fenêtre active pendant le clic
    win = 0
    while True:
        time.sleep(1 / POLL_HZ)
        down = button1_down()
        now = time.monotonic()
        if down:
            if not was_down:
                win, samples = active_window(), []
            if win:
                g = geometry(win)
                if g:
                    samples.append((now, g[0], g[1]))
                    while len(samples) > 2 and now - samples[0][0] > SAMPLE_WINDOW + 0.05:
                        samples.pop(0)
        elif was_down and win and len(samples) >= 2:
            t1, x1, y1 = samples[-1]
            recent = [s for s in samples if t1 - s[0] <= SAMPLE_WINDOW] or samples[-2:]
            if len(recent) < 2:
                recent = samples[-2:]
            t0, x0, y0 = recent[0]
            # dernier instant où la fenêtre était encore ailleurs
            moved_at = next((t for (t, x, y) in reversed(samples) if (x, y) != (x1, y1)), None)
            dt = t1 - t0
            if moved_at is not None and now - moved_at < STALE + 2 / POLL_HZ and dt > 0.005:
                vx, vy = (x1 - x0) / dt, (y1 - y0) / dt
                sp = math.hypot(vx, vy)
                if sp >= MIN_SPEED:
                    if sp > MAX_SPEED:
                        vx, vy = vx * MAX_SPEED / sp, vy * MAX_SPEED / sp
                    time.sleep(0.03)  # laisser mutter appliquer un éventuel tiling
                    if not is_maxed(win):
                        glide(win, vx, vy)
            samples = []
        was_down = down


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
