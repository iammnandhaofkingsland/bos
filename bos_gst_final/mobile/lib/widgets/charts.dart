import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../core/format.dart';
import '../core/theme.dart';

class Series {
  final String label;
  final Color color;
  final List<double> values;
  const Series(this.label, this.color, this.values);
}

/// Picks a round axis top and step so there are about four gridlines.
(double, double) niceAxis(double max) {
  if (max <= 0) return (1, 1);
  final mag = math.pow(10, (math.log(max) / math.ln10).floor()).toDouble();
  for (final m in [1.0, 2.0, 2.5, 5.0, 10.0]) {
    final step = m * mag;
    if (max / step <= 4) return ((max / step).ceil() * step, step);
  }
  return (max, max / 4);
}

class _Axes {
  static const left = 40.0, right = 44.0, top = 10.0, bottom = 22.0;
}

/// Line chart with direct end labels, optional dashed forecast tail, and a touch crosshair.
class LineChart extends StatefulWidget {
  const LineChart({super.key, required this.series, required this.dates, this.forecastFrom});
  final List<Series> series;
  final List<DateTime> dates;
  final int? forecastFrom;
  @override
  State<LineChart> createState() => _LineChartState();
}

class _LineChartState extends State<LineChart> {
  int? _hover;

  @override
  Widget build(BuildContext context) {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      _Legend(series: widget.series, dashed: widget.forecastFrom != null),
      const SizedBox(height: 6),
      LayoutBuilder(builder: (context, box) {
        final w = box.maxWidth;
        int indexAt(double x) {
          final n = widget.dates.length;
          if (n < 2) return 0;
          final t = ((x - _Axes.left) / (w - _Axes.left - _Axes.right)).clamp(0.0, 1.0);
          return (t * (n - 1)).round();
        }

        return GestureDetector(
          onPanDown: (d) => setState(() => _hover = indexAt(d.localPosition.dx)),
          onPanUpdate: (d) => setState(() => _hover = indexAt(d.localPosition.dx)),
          onPanEnd: (_) => setState(() => _hover = null),
          onPanCancel: () => setState(() => _hover = null),
          child: SizedBox(
            height: 170,
            width: w,
            child: CustomPaint(painter: _LinePainter(widget.series, widget.dates, widget.forecastFrom, _hover)),
          ),
        );
      }),
      if (_hover != null) _Readout(date: widget.dates[_hover!], series: widget.series, index: _hover!),
    ]);
  }
}

class _LinePainter extends CustomPainter {
  _LinePainter(this.series, this.dates, this.forecastFrom, this.hover);
  final List<Series> series;
  final List<DateTime> dates;
  final int? forecastFrom, hover;

  @override
  void paint(Canvas canvas, Size size) {
    if (dates.isEmpty) return;
    final all = series.expand((s) => s.values).toList();
    final (top, step) = niceAxis(all.fold<double>(1, (a, b) => math.max(a, b)));
    final low = all.fold<double>(0, (a, b) => math.min(a, b));
    final bottom = low < 0 ? -((-low / step).ceil() * step) : 0.0;
    final plotW = size.width - _Axes.left - _Axes.right, plotH = size.height - _Axes.top - _Axes.bottom;
    double x(int i) => _Axes.left + (dates.length == 1 ? 0 : i * plotW / (dates.length - 1));
    double y(double v) => _Axes.top + (top - v) * plotH / (top - bottom == 0 ? 1 : top - bottom);

    final grid = Paint()..color = C.rule..strokeWidth = 1;
    for (var v = bottom; v <= top + 0.001; v += step) {
      canvas.drawLine(Offset(_Axes.left, y(v)), Offset(size.width - _Axes.right, y(v)), grid);
      _text(canvas, shortMoney(v), Offset(_Axes.left - 6, y(v) - 7), align: TextAlign.right);
    }
    for (final i in {0, (dates.length - 1) ~/ 2, dates.length - 1}) {
      _text(canvas, '${dates[i].day}/${dates[i].month}', Offset(x(i), size.height - 15), align: TextAlign.center);
    }
    for (final s in series) {
      final solid = Paint()..color = s.color..strokeWidth = 2..style = PaintingStyle.stroke..strokeJoin = StrokeJoin.round;
      final split = forecastFrom ?? s.values.length;
      final path = Path();
      for (var i = 0; i < math.min(split, s.values.length); i++) {
        if (i == 0) {
          path.moveTo(x(i), y(s.values[i]));
        } else {
          path.lineTo(x(i), y(s.values[i]));
        }
      }
      canvas.drawPath(path, solid);
      for (var i = math.max(split - 1, 0); i < s.values.length - 1; i++) {
        _dashed(canvas, Offset(x(i), y(s.values[i])), Offset(x(i + 1), y(s.values[i + 1])), solid);
      }
      final last = s.values.length - 1;
      canvas.drawCircle(Offset(x(last), y(s.values[last])), 4, Paint()..color = Colors.white);
      canvas.drawCircle(Offset(x(last), y(s.values[last])), 3, Paint()..color = s.color);
      _text(canvas, shortMoney(s.values[last]), Offset(x(last) + 7, y(s.values[last]) - 7), weight: FontWeight.w600);
    }
    if (hover != null) {
      canvas.drawLine(Offset(x(hover!), _Axes.top), Offset(x(hover!), size.height - _Axes.bottom), Paint()..color = C.ink3..strokeWidth = 1);
    }
  }

  void _dashed(Canvas c, Offset a, Offset b, Paint p) {
    final len = (b - a).distance;
    final dir = (b - a) / (len == 0 ? 1 : len);
    for (var d = 0.0; d < len; d += 9) {
      c.drawLine(a + dir * d, a + dir * math.min(d + 5, len), p);
    }
  }

  @override
  bool shouldRepaint(covariant _LinePainter old) => old.hover != hover || old.series != series;
}

/// Grouped bars (cash in, cash out) for the last days.
class BarChart extends StatelessWidget {
  const BarChart({super.key, required this.series, required this.dates});
  final List<Series> series;
  final List<DateTime> dates;

  @override
  Widget build(BuildContext context) {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      _Legend(series: series, totals: true),
      const SizedBox(height: 6),
      SizedBox(height: 170, width: double.infinity, child: CustomPaint(painter: _BarPainter(series, dates))),
    ]);
  }
}

class _BarPainter extends CustomPainter {
  _BarPainter(this.series, this.dates);
  final List<Series> series;
  final List<DateTime> dates;

  @override
  void paint(Canvas canvas, Size size) {
    if (dates.isEmpty) return;
    final (top, step) = niceAxis(series.expand((s) => s.values).fold<double>(1, (a, b) => math.max(a, b)));
    const left = 40.0, right = 6.0;
    final plotW = size.width - left - right, plotH = size.height - _Axes.top - _Axes.bottom;
    double y(double v) => _Axes.top + (top - v) * plotH / top;
    final grid = Paint()..color = C.rule;
    for (var v = 0.0; v <= top + 0.001; v += step) {
      canvas.drawLine(Offset(left, y(v)), Offset(size.width - right, y(v)), grid);
      _text(canvas, shortMoney(v), Offset(left - 6, y(v) - 7), align: TextAlign.right);
    }
    final bw = plotW / dates.length;
    final inner = (bw - 4) / series.length;
    for (var i = 0; i < dates.length; i++) {
      for (var j = 0; j < series.length; j++) {
        final v = series[j].values[i];
        final rect = Rect.fromLTRB(left + i * bw + 2 + j * inner, y(v), left + i * bw + 2 + (j + 1) * inner - 2, y(0));
        canvas.drawRRect(RRect.fromRectAndCorners(rect, topLeft: const Radius.circular(2), topRight: const Radius.circular(2)),
            Paint()..color = series[j].color);
      }
    }
    for (final i in {0, dates.length - 1}) {
      _text(canvas, '${dates[i].day}/${dates[i].month}', Offset(left + i * bw + bw / 2, size.height - 15), align: TextAlign.center);
    }
  }

  @override
  bool shouldRepaint(covariant _BarPainter old) => old.series != series;
}

/// Health score ring.
class Gauge extends StatelessWidget {
  const Gauge({super.key, required this.score, required this.label});
  final int score;
  final String label;
  @override
  Widget build(BuildContext context) => SizedBox(
        width: 120,
        height: 120,
        child: CustomPaint(
          painter: _GaugePainter(score),
          child: Center(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Text('$score', style: money(30)),
              Text(label, style: txt(11, color: C.ink3)),
            ]),
          ),
        ),
      );
}

class _GaugePainter extends CustomPainter {
  _GaugePainter(this.score);
  final int score;
  @override
  void paint(Canvas canvas, Size size) {
    final rect = Rect.fromCircle(center: size.center(Offset.zero), radius: size.width / 2 - 8);
    final base = Paint()..color = C.rule..style = PaintingStyle.stroke..strokeWidth = 12;
    final arc = Paint()..color = C.series2..style = PaintingStyle.stroke..strokeWidth = 12..strokeCap = StrokeCap.round;
    canvas.drawArc(rect, 0, math.pi * 2, false, base);
    canvas.drawArc(rect, -math.pi / 2, math.pi * 2 * score.clamp(0, 100) / 100, false, arc);
  }

  @override
  bool shouldRepaint(covariant _GaugePainter old) => old.score != score;
}

class _Legend extends StatelessWidget {
  const _Legend({required this.series, this.dashed = false, this.totals = false});
  final List<Series> series;
  final bool dashed, totals;
  @override
  Widget build(BuildContext context) => Wrap(spacing: 14, runSpacing: 4, children: [
        for (final s in series)
          Row(mainAxisSize: MainAxisSize.min, children: [
            Container(width: 12, height: 3, color: s.color),
            const SizedBox(width: 6),
            Text(totals ? '${s.label} ₹${shortMoney(s.values.fold<double>(0, (a, b) => a + b))}' : s.label,
                style: txt(12.5, color: C.ink2)),
          ]),
        if (dashed) Text('- - forecast', style: txt(12.5, color: C.ink3)),
      ]);
}

class _Readout extends StatelessWidget {
  const _Readout({required this.date, required this.series, required this.index});
  final DateTime date;
  final List<Series> series;
  final int index;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 6),
        child: Text(
          '${date.day}/${date.month}   ${series.map((s) => '${s.label} ${rupees(s.values[index])}').join('   ')}',
          style: txt(13, weight: FontWeight.w600, color: C.ink2),
        ),
      );
}

void _text(Canvas canvas, String s, Offset at, {TextAlign align = TextAlign.left, FontWeight weight = FontWeight.w400}) {
  final tp = TextPainter(
    text: TextSpan(text: s, style: txt(10, weight: weight, color: weight == FontWeight.w400 ? C.ink3 : C.ink2)),
    textDirection: TextDirection.ltr,
  )..layout();
  final dx = switch (align) { TextAlign.right => at.dx - tp.width, TextAlign.center => at.dx - tp.width / 2, _ => at.dx };
  tp.paint(canvas, Offset(dx, at.dy));
}
