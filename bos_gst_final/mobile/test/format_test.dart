import 'package:bos_mobile/core/format.dart';
import 'package:bos_mobile/core/voice.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('Indian grouping', () {
    expect(inr(126000), '1,26,000');
    expect(inr(4200), '4,200');
    expect(inr(10000000), '1,00,00,000');
    expect(shortMoney(310000), '3.1L');
  });

  test('dictation is told apart from typing', () {
    final c = InputChannel();
    c.onChanged('R');
    c.onChanged('Ra');
    expect(c.take(), 'text');
    c.onChanged('Ramesh took 10 kg rice on credit');
    expect(c.take(), 'wispr');
  });
}
