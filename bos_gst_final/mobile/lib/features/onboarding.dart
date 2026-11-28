import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../core/api.dart';
import '../core/l10n.dart';
import '../core/motion.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/common.dart';

const kBusinessTypes = ['kirana', 'construction', 'wholesale', 'manufacturing', 'logistics', 'medical', 'textile', 'retail', 'services'];

/// Language → phone → code → business. Four short steps, one decision each.
class Onboarding extends StatefulWidget {
  const Onboarding({super.key, this.startAtSetup = false});
  final bool startAtSetup;
  @override
  State<Onboarding> createState() => _OnboardingState();
}

class _OnboardingState extends State<Onboarding> {
  late int _step = widget.startAtSetup ? 3 : 0;
  final _phone = TextEditingController();
  final _otp = TextEditingController();
  final _name = TextEditingController();
  String _type = 'kirana';
  bool _sample = true;
  bool _busy = false;
  String? _error, _devOtp;
  int _errors = 0;
  int _lastStep = 0;

  @override
  void dispose() {
    _phone.dispose();
    _otp.dispose();
    _name.dispose();
    super.dispose();
  }

  Future<void> _run(Future<void> Function() job) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await job();
    } on ApiError catch (e) {
      setState(() {
        _error = e.message;
        _errors++;
      });
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = SessionScope.of(context);
    WidgetsBinding.instance.addPostFrameCallback((_) => _lastStep = _step);
    return Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(22, 18, 22, 18),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Row(children: [
              Container(
                width: 42,
                height: 42,
                alignment: Alignment.center,
                decoration: BoxDecoration(color: C.lime, borderRadius: BorderRadius.circular(14), border: Border.all(color: C.parsley, width: 1.5),
                    boxShadow: const [BoxShadow(color: C.parsley, offset: Offset(0, 3))]),
                child: Text('B', style: money(18, color: C.parsley)),
              ),
              const SizedBox(width: 10),
              Text('BOS', style: money(22)),
            ]),
            const SizedBox(height: 18),
            // four dashes: the current step stretches, finished steps stay dark
            Row(children: [
              for (var i = 0; i < 4; i++)
                AnimatedContainer(
                  duration: Motion.base,
                  curve: Motion.out,
                  width: i == _step ? 34 : 22,
                  height: 5,
                  margin: const EdgeInsets.only(right: 6),
                  decoration: BoxDecoration(color: i <= _step ? C.parsley : C.ruleStrong, borderRadius: BorderRadius.circular(4)),
                ),
            ]),
            const SizedBox(height: 18),
            Expanded(
              child: ShakeOnce(
                trigger: _errors,
                child: AnimatedSwitcher(
                  duration: Motion.off(context) ? Duration.zero : Motion.base,
                  layoutBuilder: (current, previous) => Stack(alignment: Alignment.topLeft, children: [...previous, if (current != null) current]),
                  transitionBuilder: (c, a) => tabTransition(c, a, current: ValueKey(_step), forward: _step >= _lastStep),
                  child: KeyedSubtree(
                    key: ValueKey(_step),
                    child: switch (_step) { 0 => _language(s), 1 => _phoneStep(s), 2 => _otpStep(s), _ => _setup(s) },
                  ),
                ),
              ),
            ),
          ]),
        ),
      ),
    );
  }

  Widget _language(Session s) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(s.t('tagline'), style: txt(28, weight: FontWeight.w700, height: 1.2)),
        const SizedBox(height: 6),
        Text(s.t('choose_language'), style: txt(16, color: C.ink2)),
        const SizedBox(height: 18),
        Expanded(
          child: GridView.count(
            crossAxisCount: 2,
            mainAxisSpacing: 10,
            crossAxisSpacing: 10,
            childAspectRatio: 2.1,
            children: [
              for (final l in kLanguages)
                _Choice(
                  selected: s.lang == l.code,
                  onTap: () => s.setLang(l.code),
                  child: Text(l.native, style: txt(21, weight: FontWeight.w700)),
                ),
            ],
          ),
        ),
        FilledButton(onPressed: () => setState(() => _step = 1), child: Text(s.t('continue'))),
      ]);

  Widget _phoneStep(Session s) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(s.t('phone_title'), style: txt(28, weight: FontWeight.w700)),
        const SizedBox(height: 6),
        Text(s.t('phone_hint'), style: txt(16, color: C.ink2)),
        const SizedBox(height: 18),
        TextField(
          controller: _phone,
          autofocus: true,
          keyboardType: TextInputType.phone,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(10)],
          style: txt(20, weight: FontWeight.w600),
          decoration: const InputDecoration(prefixText: '+91  ', hintText: '98450 12345'),
        ),
        if (_error != null) Padding(padding: const EdgeInsets.only(top: 10), child: Text(_error!, style: txt(14, color: C.bad))),
        const SizedBox(height: 10),
        Text(s.t('demo_hint'), style: txt(13, color: C.ink3)),
        const Spacer(),
        FilledButton(
          onPressed: _busy
              ? null
              : () => _run(() async {
                    _devOtp = await s.requestOtp(_phone.text);
                    setState(() => _step = 2);
                  }),
          child: Text(s.t('send_code')),
        ),
      ]);

  Widget _otpStep(Session s) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Text(s.t('otp_title'), style: txt(28, weight: FontWeight.w700)),
        const SizedBox(height: 6),
        Text(s.t('otp_sent_to', {'phone': '+91 ${_phone.text}'}), style: txt(16, color: C.ink2)),
        const SizedBox(height: 18),
        TextField(
          controller: _otp,
          autofocus: true,
          keyboardType: TextInputType.number,
          textAlign: TextAlign.center,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(6)],
          style: money(28).copyWith(letterSpacing: 14),
          autofillHints: const [AutofillHints.oneTimeCode],
          onChanged: (v) {
            if (v.length == 6) _verify(s);
          },
        ),
        if (_devOtp != null) Padding(padding: const EdgeInsets.only(top: 10), child: Text('Code: $_devOtp', style: txt(14, color: C.ink3))),
        if (_error != null) Padding(padding: const EdgeInsets.only(top: 10), child: Text(_error!, style: txt(14, color: C.bad))),
        TextButton(onPressed: () => setState(() => _step = 1), child: Text(s.t('resend'))),
        const Spacer(),
        FilledButton(onPressed: _busy ? null : () => _verify(s), child: Text(s.t('verify'))),
      ]);

  void _verify(Session s) => _run(() async {
        await s.verifyOtp(_phone.text, _otp.text);
        if (s.businesses.isEmpty && mounted) setState(() => _step = 3);
      });

  Widget _setup(Session s) => ListView(children: [
        Text(s.t('setup_title'), style: txt(26, weight: FontWeight.w700)),
        const SizedBox(height: 14),
        Text(s.t('business_name'), style: txt(14, color: C.ink2)),
        const SizedBox(height: 6),
        TextField(controller: _name, textCapitalization: TextCapitalization.words, decoration: const InputDecoration(hintText: 'Lakshmi Kirana Stores')),
        const SizedBox(height: 16),
        Text(s.t('business_type'), style: txt(14, color: C.ink2)),
        const SizedBox(height: 8),
        GridView.count(
          crossAxisCount: 3,
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          mainAxisSpacing: 8,
          crossAxisSpacing: 8,
          childAspectRatio: 1.05,
          children: [
            for (final k in kBusinessTypes)
              _Choice(
                selected: _type == k,
                onTap: () => setState(() => _type = k),
                child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                  Icon(bizIcon(k), color: _type == k ? C.bahi : C.ink2),
                  const SizedBox(height: 6),
                  Text(s.typeLabel(k), textAlign: TextAlign.center, maxLines: 2, style: txt(12.5, weight: FontWeight.w500)),
                ]),
              ),
          ],
        ),
        CheckboxListTile(
          value: _sample,
          onChanged: (v) => setState(() => _sample = v ?? true),
          controlAffinity: ListTileControlAffinity.leading,
          contentPadding: EdgeInsets.zero,
          activeColor: C.bahi,
          title: Text(s.t('sample_data'), style: txt(15)),
        ),
        if (_error != null) Text(_error!, style: txt(14, color: C.bad)),
        const SizedBox(height: 8),
        FilledButton(
          onPressed: _busy
              ? null
              : () => _run(() => s.createBusiness(_name.text.trim().isEmpty ? s.typeLabel(_type) : _name.text.trim(), _type, _sample)),
          child: Text(s.t('create_business')),
        ),
        if (s.meta?['demo_mode'] == true) ...[
          const SizedBox(height: 10),
          OutlinedButton(
            style: OutlinedButton.styleFrom(minimumSize: const Size(64, 52)),
            onPressed: _busy ? null : () => _run(s.openDemoBusinesses),
            child: Text(s.t('or_demo')),
          ),
        ],
      ]);
}

class _Choice extends StatelessWidget {
  const _Choice({required this.selected, required this.onTap, required this.child});
  final bool selected;
  final VoidCallback onTap;
  final Widget child;

  @override
  Widget build(BuildContext context) => Material(
        color: selected ? C.lime : C.sheet,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(14),
          side: BorderSide(color: selected ? C.parsley : C.ruleStrong, width: 1.5),
        ),
        child: InkWell(
          borderRadius: BorderRadius.circular(14),
          onTap: onTap,
          child: Padding(padding: const EdgeInsets.all(10), child: Center(child: child)),
        ),
      );
}
