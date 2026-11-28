import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/motion.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';

/// Who owes what, oldest and riskiest first, with a one-tap WhatsApp reminder in the customer's language.
class DuesScreen extends StatefulWidget {
  const DuesScreen({super.key, required this.onRecordPayment});
  final void Function(String name) onRecordPayment;
  @override
  State<DuesScreen> createState() => _DuesScreenState();
}

class _DuesScreenState extends State<DuesScreen> {
  Json? _d;
  int _v = -1;

  Future<void> _load(Session s) async {
    try {
      final d = await s.api.get('/v1/collections?lang=${s.lang}');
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
    final rows = ((d['receivables'] as List?) ?? []).cast<Json>();

    return RefreshIndicator(
      color: C.bahi,
      onRefresh: () => _load(s),
      child: ListView(padding: const EdgeInsets.fromLTRB(16, 4, 16, 24), children: stagger([
        FigureRow(children: [
          Figure(label: s.t('total_outstanding'), value: '₹${shortMoney(asDouble(totals['outstanding']))}', color: C.haldi, size: 18),
          Figure(label: s.t('overdue'), value: '₹${shortMoney(asDouble(totals['overdue']))}', color: C.bad, size: 18),
          Figure(label: s.t('collected_week'), value: '₹${shortMoney(asDouble(totals['collected_7d']))}', color: C.tulsi, size: 18),
        ]),
        const SizedBox(height: 8),
        if (rows.isEmpty) const EmptyNote('—'),
        for (final r in rows) _DueRow(r: r, s: s, onPay: widget.onRecordPayment),
      ])),
    );
  }
}

class _DueRow extends StatelessWidget {
  const _DueRow({required this.r, required this.s, required this.onPay});
  final Json r;
  final Session s;
  final void Function(String name) onPay;

  @override
  Widget build(BuildContext context) {
    final overdue = r['status'] == 'overdue';
    return Container(
      padding: const EdgeInsets.symmetric(vertical: 14),
      decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: C.rule))),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(
            child: Row(children: [
              Flexible(child: Text('${r['name']}', style: txt(16.5, weight: FontWeight.w600), overflow: TextOverflow.ellipsis)),
              Tag(overdue ? s.t('overdue') : s.t('due'), tone: overdue && r['risk'] == 'high' ? 'bad' : overdue ? 'warn' : 'good'),
            ]),
          ),
          Text(rupees(asDouble(r['balance'])), style: money(18)),
        ]),
        const SizedBox(height: 3),
        Text('${s.t('days', {'n': r['days']})} · ${r['recommendation']}', style: txt(12.5, color: C.ink3)),
        const SizedBox(height: 10),
        Wrap(spacing: 8, runSpacing: 8, children: [
          if (r['whatsapp'] != null)
            OutlinedButton.icon(
              style: OutlinedButton.styleFrom(foregroundColor: C.parsley, backgroundColor: C.lime, minimumSize: const Size(40, 40)),
              onPressed: () => launchUrl(Uri.parse('${r['whatsapp']}'), mode: LaunchMode.externalApplication),
              icon: const Icon(Icons.chat_outlined, size: 18),
              label: const Text('WhatsApp'),
            ),
          OutlinedButton(
            style: OutlinedButton.styleFrom(minimumSize: const Size(40, 40)),
            onPressed: () => onPay('${r['name']}'),
            child: Text(s.t('record_payment')),
          ),
          OutlinedButton(
            style: OutlinedButton.styleFrom(minimumSize: const Size(40, 40)),
            onPressed: () => _khata(context),
            child: Text(s.t('khata')),
          ),
        ]),
      ]),
    );
  }

  Future<void> _khata(BuildContext context) async {
    Json d;
    try {
      d = await s.api.get('/v1/parties/${r['party_id']}');
    } on ApiError catch (e) {
      if (context.mounted) toast(context, e.message);
      return;
    }
    if (!context.mounted) return;
    final party = d['party'] as Json;
    final ledger = ((d['ledger'] as List?) ?? []).cast<Json>();
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      backgroundColor: C.paper,
      builder: (_) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: .75,
        maxChildSize: .95,
        builder: (context, scroll) => ListView(controller: scroll, padding: const EdgeInsets.fromLTRB(18, 0, 18, 24), children: [
          Text('${party['name']}', style: txt(22, weight: FontWeight.w700)),
          const SizedBox(height: 12),
          FigureRow(children: [
            Figure(label: s.t('due'), value: rupees(asDouble(party['balance'])), color: C.haldi, size: 18),
            Figure(label: s.t('overdue'), value: s.t('days', {'n': party['days']}), size: 18),
          ]),
          const SizedBox(height: 12),
          for (final e in ledger)
            Container(
              padding: const EdgeInsets.symmetric(vertical: 10),
              decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: C.rule))),
              child: Row(children: [
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text('${e['note'] ?? ''}${e['items'] == null ? '' : ' · ${e['items']}'}',
                        style: txt(14.5, color: e['void'] == true ? C.ink3 : C.ink)),
                    Text('${'${e['created_at']}'.split('T').first} · ${rupees(asDouble(e['balance_after']))}', style: txt(12, color: C.ink3)),
                  ]),
                ),
                Text('${e['direction'] == 'debit' ? '+' : '−'}${rupees(asDouble(e['amount']))}',
                    style: money(15, color: e['direction'] == 'debit' ? C.haldi : C.tulsi)),
              ]),
            ),
        ]),
      ),
    );
  }
}
