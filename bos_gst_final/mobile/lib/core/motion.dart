import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/foundation.dart' show ValueListenable;
import 'package:flutter/material.dart';

import 'theme.dart';

/// The motion system, shared by every screen. Same rules as the web console:
/// springs for things you chose, ease-out for things arriving, agents tick in order,
/// money counts, errors shake once, and everything is instant when the phone asks for less motion.
class Motion {
  static const fast = Duration(milliseconds: 180);
  static const base = Duration(milliseconds: 320);
  static const slow = Duration(milliseconds: 600);
  static const out = Curves.easeOutCubic;
  static const spring = Curves.easeOutBack;
  static const stagger = Duration(milliseconds: 45);

  /// True when the phone's "remove animations" setting is on.
  static bool off(BuildContext context) => MediaQuery.of(context).disableAnimations;
}

/// Fades and rises into place. Give each item in a list its index for a gentle stagger.
class Enter extends StatefulWidget {
  const Enter({super.key, required this.child, this.index = 0, this.dy = 14, this.duration = Motion.base});
  final Widget child;
  final int index;
  final double dy;
  final Duration duration;

  @override
  State<Enter> createState() => _EnterState();
}

class _EnterState extends State<Enter> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: widget.duration);
  Timer? _delay;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (_c.status != AnimationStatus.dismissed) return;
    if (Motion.off(context)) {
      _c.value = 1;
      return;
    }
    final wait = Motion.stagger * math.min(widget.index, 12);
    _delay = Timer(wait, () {
      if (mounted) _c.forward();
    });
  }

  @override
  void dispose() {
    _delay?.cancel();
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final a = CurvedAnimation(parent: _c, curve: Motion.out);
    return AnimatedBuilder(
      animation: a,
      child: widget.child,
      builder: (_, child) => Opacity(
        opacity: a.value,
        child: Transform.translate(offset: Offset(0, widget.dy * (1 - a.value)), child: child),
      ),
    );
  }
}

/// Money that counts to its new value instead of jumping. When the value changes,
/// it counts from where it was, and the difference floats up beside it for a moment.
class CountUp extends StatefulWidget {
  const CountUp({super.key, required this.value, required this.format, required this.style, this.showDelta = false});
  final double value;
  final String Function(double v) format;
  final TextStyle style;
  final bool showDelta;

  @override
  State<CountUp> createState() => _CountUpState();
}

class _CountUpState extends State<CountUp> {
  double? _delta;
  Timer? _clear;

  @override
  void didUpdateWidget(CountUp old) {
    super.didUpdateWidget(old);
    if (widget.showDelta && old.value != widget.value) {
      _clear?.cancel();
      setState(() => _delta = widget.value - old.value);
      _clear = Timer(const Duration(milliseconds: 1600), () {
        if (mounted) setState(() => _delta = null);
      });
    }
  }

  @override
  void dispose() {
    _clear?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final off = Motion.off(context);
    final number = TweenAnimationBuilder<double>(
      tween: Tween(begin: off ? widget.value : 0, end: widget.value),
      duration: off ? Duration.zero : const Duration(milliseconds: 700),
      curve: Motion.out,
      builder: (_, v, __) => Text(widget.format(v), style: widget.style),
    );
    if (!widget.showDelta) return number;
    final d = _delta;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      AnimatedSwitcher(
        duration: Motion.fast,
        child: d == null
            ? const SizedBox(height: 18, key: ValueKey('none'))
            : Container(
                key: ValueKey(d),
                height: 18,
                padding: const EdgeInsets.symmetric(horizontal: 6),
                decoration: BoxDecoration(color: d >= 0 ? C.parsley : C.cafe, borderRadius: BorderRadius.circular(20)),
                child: Text('${d >= 0 ? '+' : '−'}${widget.format(d.abs())}',
                    style: txt(11, weight: FontWeight.w800, color: d >= 0 ? C.lime : Colors.white)),
              ),
      ),
      number,
    ]);
  }
}

/// A soft lime ring that breathes outward, used behind the mic so it reads as "ready".
class Breathe extends StatefulWidget {
  const Breathe({super.key, required this.child, this.size = 120, this.color = C.lime, this.rings = 2});
  final Widget child;
  final double size;
  final Color color;
  final int rings;

  @override
  State<Breathe> createState() => _BreatheState();
}

class _BreatheState extends State<Breathe> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 2200));

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (Motion.off(context)) {
      _c.stop();
    } else if (!_c.isAnimating) {
      _c.repeat();
    }
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: widget.size * 1.6,
      height: widget.size * 1.6,
      child: AnimatedBuilder(
        animation: _c,
        child: widget.child,
        builder: (_, child) => Stack(alignment: Alignment.center, children: [
          for (var i = 0; i < widget.rings; i++)
            Builder(builder: (_) {
              final p = (_c.value + i / widget.rings) % 1.0;
              return Container(
                width: widget.size * (1 + .55 * p),
                height: widget.size * (1 + .55 * p),
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  border: Border.all(color: widget.color.withAlpha((140 * (1 - p)).round()), width: 2),
                ),
              );
            }),
          child!,
        ]),
      ),
    );
  }
}

/// Live waveform. [level] is 0..1; it rises when new words arrive and settles when quiet.
class Waveform extends StatefulWidget {
  const Waveform({super.key, required this.level, this.bars = 29, this.height = 52, this.color = C.lime});
  final ValueListenable<double> level;
  final int bars;
  final double height;
  final Color color;

  @override
  State<Waveform> createState() => _WaveformState();
}

class _WaveformState extends State<Waveform> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(seconds: 2))..repeat();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final still = Motion.off(context);
    return SizedBox(
      height: widget.height,
      child: AnimatedBuilder(
        animation: Listenable.merge([_c, widget.level]),
        builder: (_, __) {
          final lvl = .18 + .82 * widget.level.value.clamp(0.0, 1.0);
          return Row(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.center, children: [
            for (var i = 0; i < widget.bars; i++)
              Builder(builder: (_) {
                final centre = 1 - ((i - widget.bars / 2).abs() / (widget.bars / 2)) * .55;
                final wobble = still ? .6 : (.55 + .45 * math.sin(_c.value * 2 * math.pi * 3 + i * .7).abs());
                final h = math.max(5.0, widget.height * centre * wobble * lvl);
                return Container(
                  width: 4,
                  height: h,
                  margin: const EdgeInsets.symmetric(horizontal: 2),
                  decoration: BoxDecoration(color: widget.color, borderRadius: BorderRadius.circular(3)),
                );
              }),
          ]);
        },
      ),
    );
  }
}

/// While the server works, show the stages BOS goes through, lighting up one by one.
/// The real agent trace replaces this as soon as the answer lands.
class WorkingStages extends StatefulWidget {
  const WorkingStages({super.key, required this.labels});
  final List<String> labels;

  @override
  State<WorkingStages> createState() => _WorkingStagesState();
}

class _WorkingStagesState extends State<WorkingStages> {
  int _at = 0;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(milliseconds: 380), (t) {
      if (!mounted || _at >= widget.labels.length - 1) {
        t.cancel();
        return;
      }
      setState(() => _at++);
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 14),
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 14),
      decoration: BoxDecoration(color: C.sheet, borderRadius: BorderRadius.circular(22), border: Border.all(color: C.rule)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        for (var i = 0; i < widget.labels.length; i++)
          AnimatedOpacity(
            duration: Motion.base,
            opacity: i <= _at ? 1 : .35,
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 5),
              child: Row(children: [
                SizedBox(
                  width: 20,
                  height: 20,
                  child: i < _at
                      ? AnimatedScale(
                          scale: 1,
                          duration: Motion.base,
                          curve: Motion.spring,
                          child: Container(
                            decoration: const BoxDecoration(shape: BoxShape.circle, color: C.parsley),
                            child: const Icon(Icons.check, size: 13, color: C.lime),
                          ),
                        )
                      : i == _at
                          ? const CircularProgressIndicator(strokeWidth: 2.4, color: C.parsley, backgroundColor: C.kiwiWash)
                          : Container(decoration: BoxDecoration(shape: BoxShape.circle, border: Border.all(color: C.ruleStrong, width: 2))),
                ),
                const SizedBox(width: 12),
                Text(widget.labels[i], style: txt(14.5, weight: i == _at ? FontWeight.w700 : FontWeight.w500)),
              ]),
            ),
          ),
      ]),
    );
  }
}

/// Shakes once, for a wrong code or a refused action.
class ShakeOnce extends StatefulWidget {
  const ShakeOnce({super.key, required this.child, required this.trigger});
  final Widget child;
  final int trigger;

  @override
  State<ShakeOnce> createState() => _ShakeOnceState();
}

class _ShakeOnceState extends State<ShakeOnce> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 420));

  @override
  void didUpdateWidget(ShakeOnce old) {
    super.didUpdateWidget(old);
    if (old.trigger != widget.trigger && !Motion.off(context)) _c.forward(from: 0);
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
        animation: _c,
        child: widget.child,
        builder: (_, child) =>
            Transform.translate(offset: Offset(math.sin(_c.value * math.pi * 6) * 8 * (1 - _c.value), 0), child: child),
      );
}

/// Directional slide between tabs: the new page slides in from the side you moved towards,
/// the old one simply fades, so the two never fight for attention.
Widget tabTransition(Widget child, Animation<double> a, {required Key current, required bool forward}) {
  final curved = CurvedAnimation(parent: a, curve: Motion.out);
  if (child.key != current) return FadeTransition(opacity: curved, child: child);
  return FadeTransition(
    opacity: curved,
    child: SlideTransition(
      position: Tween<Offset>(begin: Offset(forward ? .07 : -.07, 0), end: Offset.zero).animate(curved),
      child: child,
    ),
  );
}

/// Wraps each item of a page so the page rises into place in reading order.
List<Widget> stagger(List<Widget> items) => [for (var i = 0; i < items.length; i++) Enter(index: i, child: items[i])];
