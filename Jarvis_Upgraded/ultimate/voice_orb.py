"""A soft, audio-reactive cloud sphere, drawn entirely by Qt."""
from math import cos, sin
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap, QRadialGradient


def paint_orb(p, x, y, radius, seconds=0., volume=0., state="IDLE"):
    p.save()
    p.translate(x, y)
    energy = min(1., max(0., volume))
    speed = 1.75 if state in {"THINKING", "EXECUTING", "PLANNING"} else .85
    phase = seconds * speed
    size = radius * (1 + .017 * sin(phase * 2.2) + energy * .12)
    p.scale(size, size)
    p.setPen(Qt.PenStyle.NoPen)
    glow = QRadialGradient(0., 0., 1.78)
    for position, alpha in ((0., 120), (.52, 82), (.7, 31), (1., 0)):
        glow.setColorAt(position, QColor(29, 113, 255, alpha))
    p.setBrush(glow)
    p.drawEllipse(QPointF(), 1.78, 1.78)

    disc = QPainterPath()
    disc.addEllipse(QRectF(-1, -1, 2, 2))
    p.setClipPath(disc, Qt.ClipOperation.IntersectClip)
    sky = QLinearGradient(-.1, -1., .15, 1.)
    for position, color in ((0., "#ffffff"), (.26, "#f4fbff"), (.54, "#b8e5ff"),
                            (.75, "#50b4ff"), (1., "#1069ed")):
        sky.setColorAt(position, QColor(color))
    p.fillPath(disc, sky)

    # Overlapping, feathered currents keep the silhouette round as the interior flows.
    for layer, color in enumerate(("#59c4ff", "#138aff", "#0066f4", "#0646ce")):
        t = phase * (1 + .16 * layer) + 1.6 * layer
        base = -.18 + .21 * layer + .16 * sin(t * .8) - .18 * energy
        wave = (.28 + energy * .25) * cos(t)
        for band in range(10):
            h = base + (band - 5) * .039
            path = QPainterPath(QPointF(-1.2, h + wave))
            path.cubicTo(-.64, h - .7 * sin(t), -.15, h + .48 * cos(t), .28, h - wave)
            path.cubicTo(.6, h - wave * 1.7, .9, h + .5 * sin(t), 1.2, h - .2)
            path.lineTo(1.2, 1.2)
            path.lineTo(-1.2, 1.2)
            path.closeSubpath()
            tint = QColor(color)
            tint.setAlpha(8 + band * 3)
            p.fillPath(path, tint)

    for i in range(4):
        t = phase * (.58 + i * .12) + i * 1.8
        pos = QPointF(.74 * cos(t), -.28 + .45 * sin(1.4 * t))
        mist = QRadialGradient(pos, .56 + .14 * sin(t))
        mist.setColorAt(0, QColor(255, 255, 255, 205))
        mist.setColorAt(.54, QColor(243, 251, 255, 109))
        mist.setColorAt(1, QColor(213, 244, 255, 0))
        p.fillPath(disc, mist)
    edge = QRadialGradient(0, 0, 1.)
    edge.setColorAt(.72, QColor(255, 255, 255, 0))
    edge.setColorAt(.97, QColor(218, 243, 255, 46))
    edge.setColorAt(1., QColor(255, 255, 255, 130))
    p.fillPath(disc, edge)
    p.restore()


def avatar(size, seconds=.8, volume=0., state="IDLE"):
    image = QPixmap(size * 2, size * 2)
    image.setDevicePixelRatio(2)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint_orb(p, size / 2, size / 2, size * .42, seconds, volume, state)
    p.end()
    return image
