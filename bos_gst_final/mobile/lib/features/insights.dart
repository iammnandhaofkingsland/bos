import 'package:flutter/material.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/motion.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/charts.dart';
import '../widgets/common.dart';

/// Trends, health and the lending view, all computed from the books BOS has been keeping.
class InsightsScreen extends StatefulWidget {
  const InsightsScreen({super.key});
  @override
  State<InsightsScreen> createState() => _InsightsScreenState();
}

class _InsightsScreenState extends State<InsightsScreen> {
  Json? _d;
  int _days = 30;
  int _v = -1;

  Future<void> _load(Session s) async {
    try {
      final d = await s.api.get('/v1/analytics?days=$_days');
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
    final series = ((d['series'] as List?) ?? []).cast<Json>();
    final dates = series.map((x) => DateTime.tryParse('${x['date']}') ?? DateTime.now()).toList();
    List<double> col(List<Json> rows, String k) => rows.map((x) => asDouble(x[k])).toList();
    final last14 = series.length > 14 ? series.sublist(series.length - 14) : series;
    final dates14 = dates.length > 14 ? dates.sublist(dates.length - 14) : dates;
    final forecast = ((d['forecast'] as Json?)?['next_7_days'] as List? ?? []).map(asDouble).toList();
    final fDates = [
      ...dates14,
      for (var i = 1; i <= forecast.length; i++) (dates.isEmpty ? DateTime.now() : dates.last).add(Duration(days: i)),
    ];
    final health = d['health'] as Json;
    final lending = d['lending'] as Json;

    return RefreshIndicator(
      color: C.bahi,
      onRefresh: () => _load(s),
      child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 24), children: stagger([
        SegmentedButton<int>(
          segments: const [
            ButtonSegment(value: 7, label: Text('7d')),
            ButtonSegment(value: 30, label: Text('30d')),
            ButtonSegment(value: 90, label: Text('90d')),
          ],
          selected: {_days},
          showSelectedIcon: false,
          onSelectionChanged: (v) {
            setState(() => _days = v.first);
            _load(s);
          },
        ),
        const SizedBox(height: 12),
        FigureRow(children: [
          Figure(label: s.t('revenue'), value: '₹${shortMoney(asDouble(totals['sales']))}', size: 18),
          Figure(label: s.t('profit'), value: '₹${shortMoney(asDouble(totals['profit']))}', color: C.tulsi, size: 18),
          Figure(label: s.t('expenses'), value: '₹${shortMoney(asDouble(totals['expenses']))}', size: 18),
        ]),
        SectionTitle('${s.t('revenue')} & ${s.t('profit')}'),
        _Panel(LineChart(dates: dates, series: [
          Series(s.t('revenue'), C.series1, col(series, 'sales')),
          Series(s.t('profit'), C.series2, col(series, 'profit')),
        ])),
        SectionTitle(s.t('cash_flow')),
        _Panel(BarChart(dates: dates14, series: [
          Series('In', C.series1, col(last14, 'cash_in')),
          Series('Out', C.seriesOut, col(last14, 'cash_out')),
        ])),
        SectionTitle(s.t('forecast')),
        _Panel(LineChart(
          dates: fDates,
          forecastFrom: dates14.length,
          series: [Series(s.t('forecast'), C.series1, [...col(last14, 'sales'), ...forecast])],
        )),
        SectionTitle(s.t('health')),
        _Panel(Row(children: [
          Gauge(score: asInt(health['score']), label: '${health['label']}'),
          const SizedBox(width: 16),
          Expanded(
            child: Column(children: [
              for (final e in ((health['components'] as Json?) ?? {}).entries)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  child: Row(children: [
                    SizedBox(width: 90, child: Text(e.key, style: txt(12.5, color: C.ink2))),
                    Expanded(child: Meter(value: asDouble(e.value) / 100, color: C.series2)),
                    SizedBox(width: 30, child: Text('${e.value}', textAlign: TextAlign.right, style: txt(12.5, weight: FontWeight.w600))),
                  ]),
                ),
            ]),
          ),
        ])),
        SectionTitle(s.t('lending')),
        Ledger(
          child: Figure(
            label: s.t('working_capital'),
            value: rupees(asDouble(lending['indicative_working_capital'])),
            color: C.series1,
            size: 26,
            note: '${lending['band']} · ${lending['score']}/100 · ${s.t('indicative')}',
          ),
        ),
        SectionTitle(s.t('top_items')),
        for (final i in ((d['top_items'] as List?) ?? []).cast<Json>()) _row('${i['name']}', rupees(asDouble(i['amount']))),
        SectionTitle(s.t('expense_breakdown')),
        for (final i in ((d['expenses_by_category'] as List?) ?? []).cast<Json>()) _row('${i['category']}', rupees(asDouble(i['amount']))),
      ])),
    );
  }

  Widget _row(String a, String b) => Container(
        padding: const EdgeInsets.symmetric(vertical: 11, horizontal: 2),
        decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: C.rule))),
        child: Row(children: [Expanded(child: Text(a, style: txt(15))), Text(b, style: money(15))]),
      );
}

class _Panel extends StatelessWidget {
  const _Panel(this.child);
  final Widget child;
  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(color: C.sheet, borderRadius: BorderRadius.circular(18), border: Border.all(color: C.rule)),
        child: child,
      );
}
