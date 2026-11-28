import 'package:flutter/material.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/motion.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';

/// Today at a glance, written like the top of a khata page, with the big mic underneath.
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.onSay, required this.onMic, required this.onGo});
  final void Function(String text) onSay;
  final VoidCallback onMic;
  final void Function(int tab) onGo;
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  Json? _d;
  String? _error;
  int _loadedVersion = -1;

  Future<void> _load(Session s) async {
    try {
      final d = await s.api.get('/v1/dashboard?lang=${s.lang}');
      if (!mounted) return;
      setState(() {
        _d = d;
        _error = null;
      });
      s.kpis = d['summary'] as Json?;
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = SessionScope.of(context);
    if (_loadedVersion != s.dataVersion) {
      _loadedVersion = s.dataVersion;
      _load(s);
    }
    final d = _d;
    if (d == null) {
      return _error == null ? const Center(child: CircularProgressIndicator(color: C.bahi)) : EmptyNote(_error!);
    }
    final k = d['summary'] as Json;
    final change = k['sales_change_pct'];
    final ops = (d['operations'] as Json?) ?? {};
    final type = '${(d['business'] as Json?)?['type']}';
    final lows = ((k['low_stock'] as List?) ?? []).cast<Json>();

    return RefreshIndicator(
      color: C.bahi,
      onRefresh: () => _load(s),
      child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 24), children: _staggered([
        Ledger(
          padding: EdgeInsets.zero,
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(32, 16, 16, 14),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(s.t('sales_today'), style: txt(14, color: C.ink2)),
                const SizedBox(height: 4),
                FittedBox(child: CountUp(value: asDouble(k['sales_today']), format: rupees, style: money(40, color: C.parsley))),
                const SizedBox(height: 4),
                Text(
                  change == null
                      ? s.t('bills', {'n': k['bills_today']})
                      : '${asDouble(change) >= 0 ? '▲' : '▼'} ${s.t('vs_yesterday', {'pct': asDouble(change).abs().toStringAsFixed(1)})} · ${s.t('bills', {'n': k['bills_today']})}',
                  style: txt(13, color: C.ink3),
                ),
              ]),
            ),
            const Divider(height: 1, color: C.rule),
            _cellRow(
              _Cell(label: s.t('outstanding'), value: rupees(asDouble(k['outstanding'])), color: C.haldi,
                  note: s.t('customers_owe', {'n': k['debtors']}), onTap: () => widget.onGo(3)),
              _Cell(label: s.t('low_stock_alerts'), value: '${asInt(k['low_stock_count'])}',
                  color: asInt(k['low_stock_count']) > 0 ? C.warn : C.ink,
                  note: lows.take(2).map((x) => x['name']).join(', '), onTap: () => widget.onGo(2)),
            ),
            const Divider(height: 1, color: C.rule),
            _cellRow(
              _Cell(label: s.t('profit_today'), value: rupees(asDouble(k['profit_today'])),
                  color: asDouble(k['profit_today']) >= 0 ? C.tulsi : C.bad,
                  note: '${s.t('expenses')} ${rupees(asDouble(k['expenses_today']))}', onTap: () => widget.onGo(4)),
              _Cell(label: s.t('cash_flow'), value: rupees(asDouble(k['cash_in_today'])),
                  note: '−${rupees(asDouble(k['cash_out_today']))}', onTap: () => widget.onGo(4)),
            ),
          ]),
        ),
        const SizedBox(height: 22),
        Center(child: _BigMic(onTap: widget.onMic, label: s.t('tap_to_speak'))),
        SectionTitle(s.t('try_saying')),
        for (final e in ((d['examples'] as List?) ?? []))
          InkWell(
            onTap: () => widget.onSay('$e'),
            child: Container(
              padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 4),
              decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: C.rule))),
              child: Text('“$e”', style: txt(15.5, color: C.ink)),
            ),
          ),
        if (['wholesale', 'manufacturing', 'textile', 'logistics'].contains(type)) ..._operations(s, ops),
        SectionTitle(s.t('recent')),
        ...(((d['recent'] as List?) ?? []).cast<Json>().map((r) => ListTile(
              contentPadding: const EdgeInsets.symmetric(horizontal: 4),
              title: Text('${r['transcript']}', style: txt(15, color: r['status'] == 'undone' ? C.ink3 : C.ink)),
              subtitle: Text('${r['status']}', style: txt(12, color: C.ink3)),
              trailing: r['amount'] == null ? null : Text(rupees(asDouble(r['amount'])), style: money(15)),
            ))),
      ])),
    );
  }

  /// Everything on the page rises into place in reading order, once per load.
  List<Widget> _staggered(List<Widget> items) =>
      [for (var i = 0; i < items.length; i++) Enter(key: ValueKey('h$_loadedVersion-$i'), index: i, child: items[i])];

  Widget _cellRow(Widget a, Widget b) =>
      IntrinsicHeight(child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [Expanded(child: a), const VerticalDivider(width: 1, color: C.rule), Expanded(child: b)]));

  List<Widget> _operations(Session s, Json ops) {
    final out = <Widget>[SectionTitle(s.t('operations'))];
    final pending = asInt(ops['orders_pending'] is List ? (ops['orders_pending'] as List).length : ops['orders_pending']);
    if (pending > 0) out.add(_opLine(s.t('orders_queue'), '$pending'));
    for (final p in ((ops['production'] as List?) ?? []).cast<Json>()) {
      out.add(Padding(
        padding: const EdgeInsets.symmetric(vertical: 8),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Row(children: [
            Expanded(child: Text('${p['reference']} · ${p['item'] ?? ''}', style: txt(15, weight: FontWeight.w600))),
            Text('${asDouble(p['pct']).round()}%', style: money(16)),
          ]),
          const SizedBox(height: 6),
          Meter(value: asDouble(p['pct']) / 100, color: C.series2),
          const SizedBox(height: 4),
          Text('${qty(asDouble(p['done']))} / ${qty(asDouble(p['target']))} · ${s.t('days', {'n': p['days_left'] ?? '—'})}',
              style: txt(12.5, color: C.ink3)),
        ]),
      ));
    }
    final fleet = ops['fleet'] as Json?;
    if (fleet != null) {
      out.add(_opLine('${s.t('fleet')} · ${s.t('on_road', {'n': fleet['on_road']})}', '${fleet['utilization']}%'));
    }
    return out;
  }

  Widget _opLine(String a, String b) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Row(children: [Expanded(child: Text(a, style: txt(15))), Text(b, style: money(16))]),
      );
}

class _Cell extends StatelessWidget {
  const _Cell({required this.label, required this.value, this.color = C.ink, this.note, required this.onTap});
  final String label, value;
  final String? note;
  final Color color;
  final VoidCallback onTap;
  @override
  Widget build(BuildContext context) => InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(32, 12, 12, 12),
          child: Figure(label: label, value: value, color: color, size: 21, note: note),
        ),
      );
}

class _BigMic extends StatelessWidget {
  const _BigMic({required this.onTap, required this.label});
  final VoidCallback onTap;
  final String label;
  @override
  Widget build(BuildContext context) => Column(children: [
        Semantics(
          button: true,
          label: label,
          child: GestureDetector(
            onTap: onTap,
            child: Breathe(
              size: 112,
              rings: 1,
              color: C.kiwi,
              child: Container(
              width: 112,
              height: 112,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: C.lime,
                border: Border.all(color: C.parsley, width: 2),
                boxShadow: const [BoxShadow(color: C.parsley, offset: Offset(0, 5))],
              ),
              child: const Icon(Icons.mic, color: C.parsley, size: 44),
            ),
            ),
          ),
        ),
        const SizedBox(height: 10),
        Text(label, style: txt(15, color: C.ink2)),
      ]);
}
