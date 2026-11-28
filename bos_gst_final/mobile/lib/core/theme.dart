import 'dart:ui' show FontVariation;

import 'package:flutter/material.dart';

/// The Kennect palette: Parsley Green, Mint Cream, Lemon Lime, Kiwi Green, Cafe Royale.
/// Older token names are kept so every screen picks up the new colours.
class C {
  static const parsley = Color(0xFF144419);
  static const parsleyInk = Color(0xFF0E3212);
  static const mint = Color(0xFFF2FFF2);
  static const mint2 = Color(0xFFE4FAD8);
  static const lime = Color(0xFFCDF546);
  static const kiwi = Color(0xFFA8E665);
  static const kiwiWash = Color(0xFFEAF8DA);
  static const cafe = Color(0xFF6D460D);
  static const cafeWash = Color(0xFFF6ECDD);
  static const warn = Color(0xFFC8621B);
  static const warnWash = Color(0xFFFFEEDD);
  static const bad = Color(0xFFC63B3B);
  static const badWash = Color(0xFFFDE8E6);

  static const paper = mint;
  static const sheet = Color(0xFFFFFFFF);
  static const rule = Color(0xFFD3E7CB);
  static const ruleStrong = Color(0xFFB8D4AD);
  static const margin = Color(0x00000000);       // the old ledger margin line, now invisible
  static const ink = parsley;
  static const ink2 = Color(0xFF1E3A22);
  static const ink3 = Color(0xFF5B7560);
  static const bahi = parsley;                    // primary actions
  static const bahiDeep = parsleyInk;
  static const bahiWash = kiwiWash;
  static const haldi = cafe;                      // money owed
  static const haldiMark = warn;
  static const haldiWash = warnWash;
  static const tulsi = Color(0xFF2E7D32);         // money in, profit
  static const tulsiWash = kiwiWash;
  static const series1 = Color(0xFF2E7D32);
  static const series2 = Color(0xFFC2832A);
  static const seriesOut = Color(0xFFC2832A);
}

const kFont = 'HankenGrotesk';
const kFallback = ['AnekLatin', 'AnekDevanagari', 'AnekKannada', 'AnekTamil', 'AnekTelugu', 'AnekMalayalam', 'AnekBangla'];

/// Body text at a given weight. Variable fonts need the weight passed as a variation too.
TextStyle txt(double size, {FontWeight weight = FontWeight.w400, Color color = C.ink, double? height}) => TextStyle(
      fontFamily: kFont,
      fontFamilyFallback: kFallback,
      fontSize: size,
      fontWeight: weight,
      fontVariations: [FontVariation('wght', weight.value.toDouble())],
      color: color,
      height: height,
    );

/// Money is set wide and bold, like a painted shop signboard.
TextStyle money(double size, {Color color = C.ink}) => TextStyle(
      fontFamily: kFont,
      fontFamilyFallback: kFallback,
      fontSize: size,
      fontWeight: FontWeight.w700,
      fontVariations: [FontVariation('wght', 700), FontVariation('wdth', 125)],
      color: color,
      height: 1.1,
    );

ThemeData buildTheme() {
  final base = ThemeData(
    useMaterial3: true,
    colorScheme: ColorScheme.fromSeed(seedColor: C.bahi, primary: C.bahi, surface: C.paper),
    scaffoldBackgroundColor: C.paper,
    fontFamily: kFont,
    fontFamilyFallback: kFallback,
  );
  return base.copyWith(
    textTheme: base.textTheme.apply(bodyColor: C.ink, displayColor: C.ink, fontFamily: kFont),
    appBarTheme: const AppBarTheme(backgroundColor: C.paper, foregroundColor: C.ink, elevation: 0, scrolledUnderElevation: 0),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: C.bahi,
        foregroundColor: Colors.white,
        minimumSize: const Size(64, 52),
        shape: const StadiumBorder(),
        textStyle: txt(17, weight: FontWeight.w700, color: Colors.white),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: C.ink,
        minimumSize: const Size(48, 44),
        side: const BorderSide(color: C.parsley, width: 1.5),
        shape: const StadiumBorder(),
        textStyle: txt(15, weight: FontWeight.w600),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: C.sheet,
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: C.ruleStrong)),
      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: C.ruleStrong, width: 1.5)),
      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12), borderSide: const BorderSide(color: C.parsley, width: 2)),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: C.sheet,
      indicatorColor: C.lime,
      labelTextStyle: WidgetStateProperty.resolveWith(
          (s) => txt(12.5, weight: s.contains(WidgetState.selected) ? FontWeight.w700 : FontWeight.w500,
              color: s.contains(WidgetState.selected) ? C.ink : C.ink3)),
      iconTheme: WidgetStateProperty.resolveWith(
          (s) => IconThemeData(color: s.contains(WidgetState.selected) ? C.parsley : C.ink3)),
    ),
    snackBarTheme: SnackBarThemeData(backgroundColor: C.ink, contentTextStyle: txt(15, color: Colors.white), behavior: SnackBarBehavior.floating),
  );
}
