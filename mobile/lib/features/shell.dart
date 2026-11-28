import 'package:flutter/material.dart';

import '../core/api.dart';
import '../core/format.dart';
import '../core/l10n.dart';
import '../core/motion.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../core/voice.dart';
import '../widgets/common.dart';
import '../widgets/reply.dart';
import 'dues.dart';
import 'home.dart';
import 'insights.dart';
import 'sheets.dart';
import 'stock.dart';

class Turn {
  Turn.you(this.text, this.channel) : result = null, mine = true;
  Turn.bos(this.result) : text = '', channel = '', mine = false;
  final bool mine;
  String text;
  final String channel;
  Json? result;
  bool animated = false;
}

/// The signed-in app: five tabs, one command bar, and the conversation that runs through all of them.
class Shell extends StatefulWidget {
  const Shell({super.key});
  @override
  State<Shell> createState() => _ShellState();
}

class _ShellState extends State<Shell> {
  int _tab = 0;
  bool _forward = true;
  final List<Turn> _turns = [];
  final _cmd = TextEditingController();
  final _channel = InputChannel();
  final _voice = Voice();
  final _talkScroll = ScrollController();
  bool _dictatedNow = false;
  bool _kpiLoading = false;
  String? _convoBiz;

  @override
  void dispose() {
    _cmd.dispose();
    _talkScroll.dispose();
    super.dispose();
  }

  Session get s => SessionScope.read(context);

  void _go(int i) => setState(() {
        _forward = i >= _tab;
        _tab = i;
      });

  Future<void> send(String text, String channel) async {
    text = text.trim();
    if (text.isEmpty) return;
    final bos = Turn.bos(null);
    setState(() {
      _turns.addAll([Turn.you(text, channel), bos]);
      _forward = _tab <= 1;
      _tab = 1;
    });
    _scrollDown();
    try {
      bos.result = await s.api.post('/v1/commands', {'text': text, 'channel': channel, 'language': s.lang});
    } on ApiError catch (e) {
      bos.result = {'status': 'failed', 'reply': {'text': e.message}, 'trace': [], 'cards': []};
    }
    _land(bos);
  }

  void _land(Turn bos) {
    if (!mounted) return;
    setState(() {});
    final r = bos.result!;
    s.updateKpis(r['kpis'] as Json?);
    final reply = r['reply'] as Json?;
    if (s.speakReplies && reply != null) {
      _voice.speak('${reply['text']}', langOf('${r['language'] ?? s.lang}').ttsLocale);
    }
    _scrollDown();
  }

  Future<void> _followUp(Turn turn, String action, String? value) async {
    final r = turn.result!;
    final id = r['command_id'];
    final bos = Turn.bos(null);
    final reason = (r['confirmation'] as Json?)?['reason'];
    final label = switch (action) {
      'yes' => s.t('confirm_yes'),
      'no' => s.t('cancel'),
      'undo' => s.t('undo'),
      _ => reason == 'missing_amount' ? '₹$value' : (value ?? ''),
    };
    if (action == 'fill' && (value == null || value.isEmpty)) return;
    setState(() => _turns.addAll([Turn.you(label, 'text'), bos]));
    _scrollDown();
    try {
      bos.result = switch (action) {
        'yes' => await s.api.post('/v1/commands/$id/confirm', {}),
        'no' => await s.api.post('/v1/commands/$id/cancel', {}),
        'undo' => await s.api.post('/v1/commands/undo', {}),
        _ => await s.api.post('/v1/commands/$id/confirm',
            reason == 'missing_amount' ? {'amount': double.tryParse(value!.replaceAll(RegExp(r'[^0-9.]'), '')) ?? 0} : {'party': value}),
      };
    } on ApiError catch (e) {
      bos.result = {'status': 'failed', 'reply': {'text': e.message}, 'trace': [], 'cards': []};
    }
    _land(bos);
  }

  void _scrollDown() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_talkScroll.hasClients) {
        _talkScroll.animateTo(_talkScroll.position.maxScrollExtent + 400,
            duration: const Duration(milliseconds: 300), curve: Curves.easeOut);
      }
    });
  }

  Future<void> listen() async {
    final heard = ValueNotifier<String>('');
    var sent = false;
    final ok = await _voice.listen(
      localeId: langOf(s.lang).speechLocale,
      onWords: (words, done) {
        heard.value = words;
        if (done && !sent && words.trim().isNotEmpty) {
          sent = true;
          if (mounted) Navigator.of(context).maybePop();
          send(words, 'mic');
        }
      },
    );
    if (!mounted) return;
    if (!ok) {
      toast(context, s.t('mic_unsupported'));
      return;
    }
    await showModalBottomSheet<void>(
      context: context,
      backgroundColor: C.ink,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
      builder: (_) => ListeningSheet(heard: heard, language: langOf(s.lang).native, onStop: () => _voice.stop(), t: s.t),
    );
    await _voice.stop();
    if (!sent && heard.value.trim().isNotEmpty) {
      sent = true;
      send(heard.value, 'mic');
    }
  }

  void _submitDock() {
    final ch = _channel.take();
    final text = _cmd.text;
    _cmd.clear();
    setState(() => _dictatedNow = false);
    send(text, ch);
  }

  @override
  Widget build(BuildContext context) {
    final s = SessionScope.of(context);
    final b = s.biz;
    if (_convoBiz != s.bizId) {
      _convoBiz = s.bizId;     // each business keeps its own conversation
      _turns.clear();
      _tab = 0;
    }
    final pages = [
      HomeScreen(onSay: (t) => send(t, 'text'), onMic: listen, onGo: _go),
      _talk(s),
      const StockScreen(),
      DuesScreen(onRecordPayment: (name) {
        _cmd.text = '$name paid ';
        _cmd.selection = TextSelection.collapsed(offset: _cmd.text.length);
      }),
      const InsightsScreen(),
    ];
    return Scaffold(
      appBar: AppBar(
        toolbarHeight: 66,
        titleSpacing: 18,
        title: InkWell(
          onTap: () => showBusinessSheet(context),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(b?.name ?? '', style: txt(19, weight: FontWeight.w700), overflow: TextOverflow.ellipsis),
            Text(b == null ? '' : s.typeLabel(b.type), style: txt(13, color: C.ink3)),
          ]),
        ),
        actions: [
          OutlinedButton(
            style: OutlinedButton.styleFrom(minimumSize: const Size(44, 40), shape: const StadiumBorder(), padding: const EdgeInsets.symmetric(horizontal: 12)),
            onPressed: () => showLanguageSheet(context),
            child: Text(langOf(s.lang).short, style: txt(14, weight: FontWeight.w700)),
          ),
          IconButton(onPressed: () => showSettingsSheet(context), icon: const Icon(Icons.settings_outlined), tooltip: s.t('settings')),
          const SizedBox(width: 6),
        ],
      ),
      body: Column(children: [
        Expanded(
          child: AnimatedSwitcher(
            duration: Motion.off(context) ? Duration.zero : Motion.base,
            layoutBuilder: (current, previous) => Stack(alignment: Alignment.topCenter, children: [...previous, if (current != null) current]),
            transitionBuilder: (c, a) => tabTransition(c, a, current: ValueKey('${s.bizId}-$_tab'), forward: _forward),
            child: KeyedSubtree(key: ValueKey('${s.bizId}-$_tab'), child: pages[_tab]),
          ),
        ),
        if (_dictatedNow)
          Container(
            width: double.infinity,
            color: C.sheet,
            padding: const EdgeInsets.fromLTRB(20, 6, 20, 0),
            child: Text('● ${s.t('via_wispr')}', style: txt(12, color: C.ink3)),
          ),
        _dock(s),
      ]),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: _go,
        height: 66,
        destinations: [
          NavigationDestination(icon: const Icon(Icons.home_outlined), selectedIcon: const Icon(Icons.home), label: s.t('tab_home')),
          NavigationDestination(icon: const Icon(Icons.chat_outlined), selectedIcon: const Icon(Icons.chat), label: s.t('tab_talk')),
          NavigationDestination(icon: const Icon(Icons.inventory_2_outlined), selectedIcon: const Icon(Icons.inventory_2), label: s.t('tab_stock')),
          NavigationDestination(icon: const Icon(Icons.menu_book_outlined), selectedIcon: const Icon(Icons.menu_book), label: s.t('tab_dues')),
          NavigationDestination(icon: const Icon(Icons.insights_outlined), selectedIcon: const Icon(Icons.insights), label: s.t('tab_insights')),
        ],
      ),
    );
  }

  /// The command bar. Wispr Flow's bubble types straight into this field.
  Widget _dock(Session s) => Container(
        decoration: const BoxDecoration(color: C.sheet, border: Border(top: BorderSide(color: C.ruleStrong))),
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 8),
        child: Row(children: [
          Expanded(
            child: TextField(
              controller: _cmd,
              minLines: 1,
              maxLines: 3,
              textInputAction: TextInputAction.send,
              onChanged: (v) {
                _channel.onChanged(v);
                if (_dictatedNow != _channel.dictated) setState(() => _dictatedNow = _channel.dictated);
              },
              onSubmitted: (_) => _submitDock(),
              style: txt(16),
              decoration: InputDecoration(
                hintText: s.t('type_or_dictate'),
                contentPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(26), borderSide: const BorderSide(color: C.ruleStrong)),
                enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(26), borderSide: const BorderSide(color: C.ruleStrong, width: 1.5)),
                focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(26), borderSide: const BorderSide(color: C.series1, width: 2)),
              ),
            ),
          ),
          if (_tab != 0) ...[
            const SizedBox(width: 8),
            _RoundButton(icon: Icons.mic, color: C.lime, iconColor: C.parsley, onTap: listen, label: s.t('tap_to_speak')),
          ],
          const SizedBox(width: 8),
          _RoundButton(icon: Icons.send, color: C.parsley, iconColor: C.lime, onTap: _submitDock, label: 'Send'),
        ]),
      );

  Widget _talk(Session s) {
    final k = s.kpis;
    if (k == null && !_kpiLoading) {
      _kpiLoading = true;
      s.refreshKpis().whenComplete(() => _kpiLoading = false);
    }
    return Column(children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(14, 4, 14, 8),
        child: FigureRow(children: [
          Figure(label: s.t('sales_today'), value: '', live: CountUp(value: s.kpi('sales_today'), format: rupees, style: money(17), showDelta: true)),
          Figure(label: s.t('outstanding'), value: '', live: CountUp(value: s.kpi('outstanding'), format: rupees, style: money(17), showDelta: true)),
          Figure(label: s.t('low_stock_alerts'), value: '${asInt(k?['low_stock_count'])}', size: 17),
        ]),
      ),
      Expanded(
        child: _turns.isEmpty
            ? EmptyNote(s.t('empty_talk'))
            : ListView.builder(
                controller: _talkScroll,
                padding: const EdgeInsets.fromLTRB(14, 4, 14, 20),
                itemCount: _turns.length,
                itemBuilder: (context, i) {
                  final turn = _turns[i];
                  if (turn.mine) return Enter(key: ObjectKey(turn), dy: 10, child: _YouBubble(turn: turn, via: _via(s, turn.channel)));
                  if (turn.result == null) {
                    return WorkingStages(
                      key: ObjectKey(turn),
                      labels: [for (final k in ['st_heard', 'st_understood', 'st_matched', 'st_checked', 'st_books', 'st_reply']) s.t(k)],
                    );
                  }
                  final animate = !turn.animated;
                  turn.animated = true;
                  return ReplySlip(
                    key: ObjectKey(turn),
                    result: turn.result!,
                    animate: animate,
                    t: s.t,
                    onSpeak: () => _voice.speak('${(turn.result!['reply'] as Json?)?['text'] ?? ''}',
                        langOf('${turn.result!['language'] ?? s.lang}').ttsLocale),
                    onAction: (a, v) => _followUp(turn, a, v),
                  );
                },
              ),
      ),
    ]);
  }

  String _via(Session s, String ch) => ch == 'wispr' ? s.t('via_wispr') : ch == 'mic' ? s.t('via_mic') : s.t('via_text');
}

class _YouBubble extends StatelessWidget {
  const _YouBubble({required this.turn, required this.via});
  final Turn turn;
  final String via;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: 10, left: 48),
        child: Column(crossAxisAlignment: CrossAxisAlignment.end, children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 11),
            decoration: const BoxDecoration(
              color: C.ink,
              borderRadius: BorderRadius.only(
                  topLeft: Radius.circular(20), topRight: Radius.circular(20), bottomLeft: Radius.circular(20), bottomRight: Radius.circular(6)),
            ),
            child: Text(turn.text, style: txt(16, color: Colors.white)),
          ),
          const SizedBox(height: 4),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
            decoration: BoxDecoration(color: turn.channel == 'wispr' ? C.lime : Colors.transparent, borderRadius: BorderRadius.circular(20)),
            child: Text('● $via', style: txt(11.5, weight: turn.channel == 'wispr' ? FontWeight.w700 : FontWeight.w400, color: turn.channel == 'wispr' ? C.parsley : C.ink3)),
          ),
        ]),
      );
}

class _RoundButton extends StatelessWidget {
  const _RoundButton({required this.icon, required this.color, required this.onTap, required this.label, this.iconColor = Colors.white});
  final IconData icon;
  final Color color, iconColor;
  final VoidCallback onTap;
  final String label;
  @override
  Widget build(BuildContext context) => Semantics(
        button: true,
        label: label,
        child: Material(
          color: color,
          shape: const CircleBorder(side: BorderSide(color: C.parsley, width: 1.5)),
          child: InkWell(
            customBorder: const CircleBorder(),
            onTap: onTap,
            child: SizedBox(width: 50, height: 50, child: Icon(icon, color: iconColor, size: 22)),
          ),
        ),
      );
}
