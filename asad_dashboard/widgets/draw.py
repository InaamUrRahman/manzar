"""Cairo drawing helpers: logo, line-art weather icons and music notes."""
from __future__ import annotations

import math

import cairo

from ..services.weather import weather_category


def rounded_rect(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2.0, h / 2.0))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2.0, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2.0)
    cr.arc(x + r, y + h - r, r, math.pi / 2.0, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3.0 * math.pi / 2.0)
    cr.close_path()


def draw_logo(cr, width, height, alpha=1.0):
    rounded_rect(cr, 0, 0, width, height, width * 0.28)
    grad = cairo.LinearGradient(0, 0, width, height)
    grad.add_color_stop_rgba(0.0, 0.46, 0.90, 0.65, alpha)
    grad.add_color_stop_rgba(1.0, 0.20, 0.72, 0.74, alpha)
    cr.set_source(grad)
    cr.fill()
    cr.save()
    w, h = width, height
    cr.set_line_width(w * 0.105)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_source_rgba(0.043, 0.106, 0.149, alpha)
    # Stylised A mark for Asad.
    cr.move_to(w * 0.275, h * 0.73)
    cr.line_to(w * 0.50, h * 0.285)
    cr.line_to(w * 0.725, h * 0.73)
    cr.stroke()
    cr.move_to(w * 0.385, h * 0.585)
    cr.line_to(w * 0.615, h * 0.585)
    cr.stroke()
    cr.arc(w * 0.79, h * 0.21, w * 0.06, 0, 2 * math.pi)
    cr.set_source_rgba(0.95, 0.97, 0.99, alpha)
    cr.fill()
    cr.restore()


def draw_music_note(cr, cx, cy, size, rgb):
    cr.save()
    cr.translate(cx - size / 2.0, cy - size / 2.0)
    cr.scale(size, size)
    cr.set_source_rgba(*rgb)
    # heads
    for hx, hy in ((0.31, 0.74), (0.71, 0.64)):
        cr.save()
        cr.translate(hx, hy)
        cr.rotate(-0.38)
        cr.scale(0.15, 0.105)
        cr.arc(0, 0, 1, 0, 2 * math.pi)
        cr.restore()
        cr.fill()
    # stems
    cr.set_line_width(0.065)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.move_to(0.435, 0.70)
    cr.line_to(0.435, 0.26)
    cr.move_to(0.835, 0.60)
    cr.line_to(0.835, 0.16)
    cr.stroke()
    # beam
    cr.move_to(0.435, 0.25)
    cr.line_to(0.835, 0.15)
    cr.line_to(0.835, 0.29)
    cr.line_to(0.435, 0.39)
    cr.close_path()
    cr.fill()
    cr.restore()


def _cloud_path(cr, x, y, w, h):
    cr.new_sub_path()
    cr.move_to(x + 0.18 * w, y + 0.84 * h)
    cr.line_to(x + 0.82 * w, y + 0.84 * h)
    cr.curve_to(x + 1.02 * w, y + 0.84 * h, x + 1.02 * w, y + 0.56 * h, x + 0.80 * w, y + 0.56 * h)
    cr.curve_to(x + 0.82 * w, y + 0.26 * h, x + 0.46 * w, y + 0.18 * h, x + 0.38 * w, y + 0.44 * h)
    cr.curve_to(x + 0.14 * w, y + 0.38 * h, x + 0.02 * w, y + 0.66 * h, x + 0.18 * w, y + 0.84 * h)
    cr.close_path()


def _sun(cr, cx, cy, radius, rays=True):
    cr.new_sub_path()
    cr.arc(cx, cy, radius, 0, 2 * math.pi)
    cr.stroke()
    if rays:
        for index in range(8):
            angle = index * math.pi / 4.0 + math.pi / 8.0
            r1 = radius + 0.075
            r2 = radius + 0.155
            cr.move_to(cx + math.cos(angle) * r1, cy + math.sin(angle) * r1)
            cr.line_to(cx + math.cos(angle) * r2, cy + math.sin(angle) * r2)
        cr.stroke()


def _moon(cr, cx, cy, radius):
    cr.save()
    cr.new_sub_path()
    cr.arc(cx, cy, radius, 0, 2 * math.pi)
    cr.new_sub_path()
    cr.arc(cx + radius * 0.44, cy - radius * 0.24, radius * 0.86, 0, 2 * math.pi)
    cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    cr.fill()
    cr.restore()


def draw_weather_icon(cr, x, y, size, code, is_day, rgb):
    category = weather_category(code)
    cr.save()
    cr.translate(x, y)
    cr.scale(size, size)
    cr.set_source_rgba(*rgb)
    cr.set_line_width(0.072)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)

    if category == "clear":
        if is_day:
            _sun(cr, 0.5, 0.5, 0.19, rays=True)
        else:
            _moon(cr, 0.5, 0.5, 0.31)
    elif category == "partly":
        if is_day:
            _sun(cr, 0.38, 0.36, 0.135, rays=True)
        else:
            _moon(cr, 0.38, 0.36, 0.22)
        _cloud_path(cr, 0.40, 0.47, 0.57, 0.45)
        cr.stroke()
    elif category == "cloudy":
        _cloud_path(cr, 0.13, 0.24, 0.74, 0.56)
        cr.stroke()
    elif category == "fog":
        _cloud_path(cr, 0.16, 0.12, 0.68, 0.50)
        cr.stroke()
        cr.set_line_width(0.062)
        for yy, x1, x2 in ((0.72, 0.20, 0.80), (0.83, 0.30, 0.86), (0.94, 0.18, 0.64)):
            cr.move_to(x1, yy)
            cr.line_to(x2, yy)
        cr.stroke()
    elif category == "drizzle":
        _cloud_path(cr, 0.15, 0.13, 0.70, 0.50)
        cr.stroke()
        cr.set_line_width(0.066)
        for xx in (0.34, 0.50, 0.66):
            cr.move_to(xx, 0.79)
            cr.line_to(xx, 0.88)
        cr.stroke()
    elif category == "rain":
        _cloud_path(cr, 0.15, 0.11, 0.70, 0.50)
        cr.stroke()
        cr.set_line_width(0.066)
        for xx in (0.34, 0.50, 0.66):
            cr.move_to(xx, 0.76)
            cr.line_to(xx - 0.045, 0.93)
        cr.stroke()
    elif category == "snow":
        _cloud_path(cr, 0.15, 0.11, 0.70, 0.50)
        cr.stroke()
        cr.set_line_width(0.058)
        for cx, cy in ((0.34, 0.84), (0.50, 0.91), (0.66, 0.84)):
            r = 0.055
            cr.move_to(cx - r, cy)
            cr.line_to(cx + r, cy)
            cr.move_to(cx, cy - r)
            cr.line_to(cx, cy + r)
        cr.stroke()
    elif category == "thunder":
        _cloud_path(cr, 0.15, 0.10, 0.70, 0.48)
        cr.stroke()
        cr.move_to(0.54, 0.58)
        cr.line_to(0.40, 0.79)
        cr.line_to(0.50, 0.79)
        cr.line_to(0.44, 0.98)
        cr.line_to(0.64, 0.71)
        cr.line_to(0.53, 0.71)
        cr.line_to(0.60, 0.58)
        cr.close_path()
        cr.fill()
    else:
        _cloud_path(cr, 0.13, 0.24, 0.74, 0.56)
        cr.stroke()
    cr.restore()
