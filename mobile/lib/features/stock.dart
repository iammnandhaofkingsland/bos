import 'package:flutter/material.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/motion.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';

/// Stock: what to reorder first, then every item with how many days it will last.
class StockScreen extends StatefulWidget {
  const StockScreen({super.key});
  @override
  State<StockScreen> createState() => _StockScreenState();
}

class _StockScreenState extends State<StockScreen> {
  Json? _d;
  String _filter = 'all';
  int _v = -1;

  Future<void> _load(Session s) async {
    try {
      final d = await s.api.get('/v1/inventory');
      if (mounted) setState(() => _d = d);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = SessionScope.of(context);
    if (_v != s.dataVersion) {
      _v = s.dataVersion;
      _load(s);
    }
    final d = _d;
    if (d == null) return const Center(child: CircularProgressIndicator(color: C.bahi));
    final totals = d['totals'] as Json;
    final items = ((d['items'] as List?) ?? []).cast<Json>().where((i) => i['service'] != true && (_filter == 'all' || i['status'] == _filter)).toList();
    final reorder = ((d['reorder'] as List?) ?? []).cast<Json>();
    final expiring = asInt(totals['expiring']);

    return RefreshIndicator(
      color: C.bahi,
      onRefresh: () => _load(s),
      child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 24), children: stagger([
        FigureRow(children: [
          Figure(label: s.t('stock_value'), value: '₹${shortMoney(asDouble(totals['stock_value']))}', size: 18),
          Figure(label: s.t('low'), value: '${totals['low']}', color: C.warn, size: 18),
          expiring > 0
              ? Figure(label: s.t('expires_in', {'n': 60}), value: '$expiring', color: C.bad, size: 18)
              : Figure(label: s.t('out'), value: '${totals['out']}', color: C.bad, size: 18),
        ]),
        const SizedBox(height: 12),
        SegmentedButton<String>(
          segments: [
            ButtonSegment(value: 'all', label: Text(s.t('all'))),
            ButtonSegment(value: 'low', label: Text(s.t('low'))),
            ButtonSegment(value: 'out', label: Text(s.t('out'))),
          ],
          selected: {_filter},
          showSelectedIcon: false,
          onSelectionChanged: (v) => setState(() => _filter = v.first),
        ),
        if (_filter == 'all' && reorder.isNotEmpty) ...[
          SectionTitle(s.t('reorder_title')),
          Ledger(
            child: Column(children: [
              for (final i in reorder)
                _Line(
                  title: '${i['name']}',
                  sub: '${qty(asDouble(i['available']))} ${i['unit']} ${s.t('in_stock')}'
                      '${i['days_of_cover'] == null ? '' : ' · ${s.t('days_left', {'n': i['days_of_cover']})}'}',
                  trailing: '+${qty(asDouble(i['suggested_reorder']))} ${i['unit']}',
                ),
            ]),
          ),
        ],
        SectionTitle(s.t('tab_stock')),
        if (items.isEmpty) const EmptyNote('—'),
        for (final i in items) _ItemRow(item: i, s: s),
      ])),
    );
  }
}

class _ItemRow extends StatelessWidget {
  const _ItemRow({required this.item, required this.s});
  final Json item;
  final Session s;
  @override
  Widget build(BuildContext context) {
    final status = '${item['status']}';
    final reorderLevel = asDouble(item['reorder_level']);
    final avail = asDouble(item['available']);
    final fill = reorderLevel > 0 ? avail / (reorderLevel * 3) : 0.7;
    final bits = <String>[
      '₹${inr(asDouble(item['sale_price']))}/${item['unit']}',
      if (asDouble(item['reserved']) > 0) s.t('reserved', {'n': qty(asDouble(item['reserved']))}),
      if (item['days_of_cover'] != null) s.t('days_left', {'n': item['days_of_cover']}),
      if (item['days_to_expiry'] != null) s.t('expires_in', {'n': item['days_to_expiry']}),
    ];
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 12),
      decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: C.rule))),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(
            child: Row(children: [
              Flexible(child: Text('${item['name']}', style: txt(16, weight: FontWeight.w600), overflow: TextOverflow.ellipsis)),
              if (status != 'ok') Tag(s.t(status), tone: status == 'out' ? 'bad' : 'warn'),
            ]),
          ),
          Text('${qty(avail)} ', style: money(17)),
          Text('${item['unit']}', style: txt(13, color: C.ink2)),
        ]),
        const SizedBox(height: 8),
        Meter(value: fill, color: status == 'ok' ? C.series1 : status == 'out' ? C.bad : C.warn),
        const SizedBox(height: 5),
        Text(bits.join(' · '), style: txt(12.5, color: C.ink3)),
      ]),
    );
  }
}

class _Line extends StatelessWidget {
  const _Line({required this.title, required this.sub, required this.trailing});
  final String title, sub, trailing;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Row(children: [
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(title, style: txt(15.5, weight: FontWeight.w500)),
              Text(sub, style: txt(12.5, color: C.ink3)),
            ]),
          ),
          Text(trailing, style: money(15.5)),
        ]),
      );
}
