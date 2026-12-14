"""Transport icons drawn in code (no image files): play, pause, stop, loop, block as region.

The symbols follow the usual convention of audio programs. They are drawn in the palette's text colour, so
they work in light and dark themes.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication

SIZE = 64


def _colour() -> QColor:
    app = QApplication.instance()
    return app.palette().color(QPalette.ColorRole.WindowText) if app else QColor("black")


def _icon(draw) -> QIcon:
    pm = QPixmap(SIZE, SIZE)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = _colour()
    p.setPen(QPen(c, 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(c)
    draw(p, c)
    p.end()
    return QIcon(pm)


def play() -> QIcon:
    def d(p, c):
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(QPolygonF([QPointF(18, 12), QPointF(52, 32), QPointF(18, 52)]))
    return _icon(d)


def pause() -> QIcon:
    def d(p, c):
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(16, 12, 11, 40), 2, 2)
        p.drawRoundedRect(QRectF(37, 12, 11, 40), 2, 2)
    return _icon(d)


def stop() -> QIcon:
    def d(p, c):
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(15, 15, 34, 34), 3, 3)
    return _icon(d)


def loop() -> QIcon:
    """Two arrows on a circle (the usual 'cycle' symbol)."""
    def d(p, c):
        p.setBrush(Qt.BrushStyle.NoBrush)
        r = QRectF(12, 12, 40, 40)
        p.drawArc(r, 20 * 16, 140 * 16)
        p.drawArc(r, 200 * 16, 140 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        for ang in (160.0, 340.0):                    # arrow heads at the ends of the arcs (counter-clockwise)
            a = math.radians(ang)
            tip = QPointF(32 + 20 * math.cos(a), 32 - 20 * math.sin(a))
            tang = QPointF(-math.sin(a), -math.cos(a))   # direction of travel (counter-clockwise on screen)
            norm = QPointF(math.cos(a), -math.sin(a))
            head = QPolygonF([tip + tang * 10, tip - norm * 9, tip + norm * 9])
            p.drawPolygon(head)
    return _icon(d)


def block_region() -> QIcon:
    """Brackets around a block: 'selected block as region'."""
    def d(p, c):
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.moveTo(20, 12); path.lineTo(12, 12); path.lineTo(12, 52); path.lineTo(20, 52)
        path.moveTo(44, 12); path.lineTo(52, 12); path.lineTo(52, 52); path.lineTo(44, 52)
        p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(44, 160, 44))
        p.drawRect(QRectF(22, 18, 20, 28))
    return _icon(d)
