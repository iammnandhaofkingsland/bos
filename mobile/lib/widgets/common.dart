import 'package:flutter/material.dart';

import '../core/theme.dart';

/// A sheet of ledger paper: white, ruled border, the red margin line down the left.
class Ledger extends StatelessWidget {
  const Ledger({super.key, required this.child, this.padding = const EdgeInsets.fromLTRB(28, 14, 14, 14)});
  final Widget child;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: C.sheet,
        borderRadius: BorderRadius.circular(22),
        border: Border.all(color: C.rule),
      ),
      clipBehavior: Clip.antiAlias,
      child: Stack(children: [
        Positioned(left: 16, top: 0, bottom: 0, child: Container(width: 1.5, color: C.margin)),
        Padding(padding: padding, child: child),
      ]),
    );
  }
}

/// One figure with its label, as used in the KPI strips and summary rows.
class Figure extends StatelessWidget {
  const Figure({super.key, required this.label, required this.value, this.color = C.ink, this.size = 20, this.note, this.live});
  final String label, value;
  final Widget? live;
  final String? note;
  final Color color;
  final double size;

  @override
  Widget build(BuildContext context) {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
      Text(label, style: txt(12.5, color: C.ink3), maxLines: 2, overflow: TextOverflow.ellipsis),
      const SizedBox(height: 4),
      FittedBox(fit: BoxFit.scaleDown, alignment: Alignment.centerLeft, child: live ?? Text(value, style: money(size, color: color))),
      if (note != null) ...[const SizedBox(height: 3), Text(note!, style: txt(12, color: C.ink3), maxLines: 1, overflow: TextOverflow.ellipsis)],
    ]);
  }
}

/// Three figures side by side, divided by rules.
class FigureRow extends StatelessWidget {
  const FigureRow({super.key, required this.children});
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final cells = <Widget>[];
    for (var i = 0; i < children.length; i++) {
      if (i > 0) cells.add(Container(width: 1, height: 44, color: C.rule));
      cells.add(Expanded(child: Padding(padding: const EdgeInsets.symmetric(horizontal: 10), child: children[i])));
    }
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 2),
      decoration: BoxDecoration(color: C.sheet, borderRadius: BorderRadius.circular(18), border: Border.all(color: C.rule)),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: cells),
    );
  }
}

class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) =>
      Padding(padding: const EdgeInsets.fromLTRB(2, 22, 2, 8), child: Text(text, style: txt(15, weight: FontWeight.w600, color: C.ink2)));
}

class Tag extends StatelessWidget {
  const Tag(this.text, {super.key, this.tone = 'warn'});
  final String text, tone;
  @override
  Widget build(BuildContext context) {
    final (bg, fg) = switch (tone) {
      'bad' => (C.badWash, C.bad),
      'good' => (C.tulsiWash, C.tulsi),
      _ => (C.warnWash, C.warn),
    };
    return Container(
      margin: const EdgeInsets.only(left: 8),
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(20)),
      child: Text(text, style: txt(11.5, weight: FontWeight.w600, color: fg)),
    );
  }
}

/// A thin progress bar.
class Meter extends StatelessWidget {
  const Meter({super.key, required this.value, this.color = C.series1});
  final double value;
  final Color color;
  @override
  Widget build(BuildContext context) => ClipRRect(
        borderRadius: BorderRadius.circular(4),
        child: LinearProgressIndicator(value: value.clamp(0.0, 1.0), minHeight: 5, backgroundColor: C.rule, color: color),
      );
}

class EmptyNote extends StatelessWidget {
  const EmptyNote(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) =>
      Padding(padding: const EdgeInsets.all(24), child: Text(text, textAlign: TextAlign.center, style: txt(15, color: C.ink3)));
}

IconData bizIcon(String type) => switch (type) {
      'kirana' => Icons.storefront_outlined,
      'construction' => Icons.construction,
      'wholesale' => Icons.inventory_2_outlined,
      'manufacturing' => Icons.factory_outlined,
      'logistics' => Icons.local_shipping_outlined,
      'medical' => Icons.medical_services_outlined,
      'textile' => Icons.checkroom_outlined,
      'retail' => Icons.shopping_bag_outlined,
      'services' => Icons.handyman_outlined,
      _ => Icons.store_outlined,
    };

void toast(BuildContext context, String message) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}
