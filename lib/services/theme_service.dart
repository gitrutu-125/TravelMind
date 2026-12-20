import 'package:flutter/material.dart';
import 'package:hive_flutter/hive_flutter.dart';

class ThemeService {
  static final ValueNotifier<ThemeMode> mode =
      ValueNotifier(ThemeMode.system);

  static Future<void> load() async {
    final value = Hive.box('settings').get('themeMode', defaultValue: 'system');
    mode.value = switch (value) {
      'light' => ThemeMode.light,
      'dark' => ThemeMode.dark,
      _ => ThemeMode.system,
    };
  }

  static Future<void> setMode(ThemeMode value) async {
    mode.value = value;
    await Hive.box('settings').put('themeMode', switch (value) {
      ThemeMode.light => 'light',
      ThemeMode.dark => 'dark',
      ThemeMode.system => 'system',
    });
  }
}
