import 'dart:async';

import 'package:flutter/material.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/motion.dart';
import '../core/theme.dart';

/// BOS's answer to one sentence: the spoken reply, each agent ticking through, then the receipts.
class ReplySlip extends StatefulWidget {
  const ReplySlip({
    super.key,
    required this.result,
    required this.animate,
    required this.t,
    required this.onSpeak,
    required this.onAction,
  });

  final Json result;
  final bool animate;
  final String Function(String key) t;
  final VoidCallback onSpeak;
  final void Function(String action, String? value) onAction;

  @override
  State<ReplySlip> createState() => _ReplySlipState();
}

class _ReplySlipState extends State<ReplySlip> {
  int _shown = 0;
  Timer? _timer;
  final _field = TextEditingController();

  List<Json> get _trace =>
      ((widget.result['trace'] as List?) ?? []).cast<Json>().where((x) => x['agent'] != 'You').toList();

  @override
  void initState() {
    super.initState();
    if (widget.animate) {
      // the one orchestrated motion in the app: agents tick through in order
      _timer = Timer.periodic(const Duration(milliseconds: 170), (t) {
        if (!mounted || _shown >= _trace.length) {
          t.cancel();
          return;
        }
        setState(() => _shown++);
      });
    } else {
      _shown = 1 << 20;
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    _field.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final r = widget.result;
    final reply = (r['reply'] as Json?)?['text'] as String? ?? '';
    final cards = ((r['cards'] as List?) ?? []).cast<Json>();
    final status = '${r['status']}';
    final done = _shown >= _trace.length;
    final engine = r['engine'] == 'claude' ? 'Claude' : r['engine'] == 'rules' ? 'BOS rules' : '';

    return Container(
      margin: const EdgeInsets.only(bottom: 14),
      decoration: BoxDecoration(color: C.sheet, borderRadius: BorderRadius.circular(22), border: Border.all(color: C.parsley, width: 1.5),
          boxShadow: const [BoxShadow(color: C.parsley, offset: Offset(0, 3))]),
      clipBehavior: Clip.antiAlias,
      child: Stack(children: [
        Positioned(left: 22, top: 0, bottom: 0, child: Container(width: 1.5, color: C.margin)),
        Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(36, 12, 8, 10),
            child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Expanded(
                child: widget.animate
                    ? Enter(dy: 8, child: Text(reply, style: txt(17.5, weight: FontWeight.w500, height: 1.5)))
                    : Text(reply, style: txt(17.5, weight: FontWeight.w500, height: 1.5)),
              ),
              IconButton(onPressed: widget.onSpeak, icon: const Icon(Icons.volume_up_outlined, size: 20), tooltip: 'Play reply'),
            ]),
          ),
          Container(
            color: C.paper,
            padding: const EdgeInsets.fromLTRB(28, 10, 14, 10),
            child: Column(children: [
              for (var i = 0; i < _trace.length; i++) _AgentLine(step: _trace[i], visible: i < _shown),
            ]),
          ),
          AnimatedOpacity(
            opacity: done ? 1 : 0,
            duration: const Duration(milliseconds: 300),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              for (var i = 0; i < cards.length; i++)
                done && widget.animate ? Enter(index: i + 1, child: _Receipt(card: cards[i])) : _Receipt(card: cards[i]),
              if (status == 'needs_confirmation') _confirm(r),
              if (status == 'executed' && r['undo_available'] == true)
                Padding(
                  padding: const EdgeInsets.fromLTRB(28, 4, 14, 0),
                  child: Align(
                    alignment: Alignment.centerLeft,
                    child: TextButton.icon(
                      onPressed: () => widget.onAction('undo', null),
                      icon: const Icon(Icons.undo, size: 18),
                      label: Text(widget.t('undo')),
                    ),
                  ),
                ),
              Padding(
                padding: const EdgeInsets.fromLTRB(36, 6, 14, 12),
                child: Text('$engine · ${r['latency_ms'] ?? ''} ms', style: txt(11.5, color: C.ink3)),
              ),
            ]),
          ),
        ]),
      ]),
    );
  }

  Widget _confirm(Json r) {
    final reason = (r['confirmation'] as Json?)?['reason'];
    if (reason == 'missing_amount' || reason == 'missing_party') {
      final amount = reason == 'missing_amount';
      return Padding(
        padding: const EdgeInsets.fromLTRB(36, 8, 14, 4),
        child: Row(children: [
          Expanded(
            child: TextField(
              controller: _field,
              keyboardType: amount ? const TextInputType.numberWithOptions(decimal: true) : TextInputType.name,
              decoration: InputDecoration(hintText: amount ? '₹' : widget.t('name'), isDense: true),
              onSubmitted: (v) => widget.onAction('fill', v.trim()),
            ),
          ),
          const SizedBox(width: 8),
          FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(64, 44)),
            onPressed: () => widget.onAction('fill', _field.text.trim()),
            child: Text(widget.t('save')),
          ),
          const SizedBox(width: 6),
          OutlinedButton(onPressed: () => widget.onAction('no', null), child: Text(widget.t('cancel'))),
        ]),
      );
    }
    return Padding(
      padding: const EdgeInsets.fromLTRB(36, 8, 14, 4),
      child: Row(children: [
        FilledButton(
          style: FilledButton.styleFrom(minimumSize: const Size(64, 44)),
          onPressed: () => widget.onAction('yes', null),
          child: Text(widget.t('confirm_yes')),
        ),
        const SizedBox(width: 8),
        OutlinedButton(onPressed: () => widget.onAction('no', null), child: Text(widget.t('cancel'))),
      ]),
    );
  }
}

class _AgentLine extends StatelessWidget {
  const _AgentLine({required this.step, required this.visible});
  final Json step;
  final bool visible;

  @override
  Widget build(BuildContext context) {
    final st = '${step['status']}';
    final color = st == 'waiting' ? C.warn : (st == 'blocked' || st == 'error') ? C.bad : C.tulsi;
    final icon = st == 'waiting' ? Icons.more_horiz : (st == 'blocked' || st == 'error') ? Icons.close : Icons.check;
    final detail = '${step['detail'] ?? ''}';
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        AnimatedScale(
          scale: visible ? 1 : .6,
          duration: Motion.base,
          curve: Motion.spring,
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 220),
            width: 18,
            height: 18,
            margin: const EdgeInsets.only(top: 2, right: 10),
            decoration: BoxDecoration(shape: BoxShape.circle, color: visible ? color : C.rule),
            child: visible ? Icon(icon, size: 12, color: Colors.white) : null,
          ),
        ),
        Expanded(
          child: AnimatedOpacity(
            opacity: visible ? 1 : .35,
            duration: Motion.base,
            child: Text.rich(
            TextSpan(children: [
              TextSpan(text: '${step['agent']} ', style: txt(13.5, weight: FontWeight.w700)),
              TextSpan(text: '${step['title']}', style: txt(13.5, color: C.ink2)),
              if (detail.isNotEmpty) TextSpan(text: '\n$detail', style: txt(12, color: C.ink3, height: 1.5)),
            ]),
          ),
          ),
        ),
      ]),
    );
  }
}

class _Receipt extends StatelessWidget {
  const _Receipt({required this.card});
  final Json card;

  @override
  Widget build(BuildContext context) {
    final tone = '${card['tone']}';
    final color = switch (tone) { 'good' => C.tulsi, 'warning' => C.cafe, 'bad' => C.bad, _ => C.ink };
    final amount = card['amount'];
    return Container(
      margin: const EdgeInsets.fromLTRB(36, 0, 14, 0),
      padding: const EdgeInsets.symmetric(vertical: 10),
      decoration: const BoxDecoration(border: Border(bottom: BorderSide(color: C.rule))),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          Expanded(child: Text('${card['title']}', style: txt(15, weight: FontWeight.w600, color: tone == 'neutral' ? C.ink : color))),
          if (amount != null) Text(rupees(asDouble(amount)), style: money(16, color: tone == 'good' ? C.tulsi : C.ink)),
        ]),
        if ('${card['subtitle'] ?? ''}'.isNotEmpty)
          Padding(padding: const EdgeInsets.only(top: 3), child: Text('${card['subtitle']}', style: txt(12.5, color: C.ink3))),
      ]),
    );
  }
}
