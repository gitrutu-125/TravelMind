import 'package:flutter/material.dart';
import '../../main.dart' show authService;

enum SettingsSection { preferences, safety, notifications }

class AccountSettingsScreen extends StatefulWidget {
  final SettingsSection section;
  const AccountSettingsScreen({super.key, required this.section});

  @override
  State<AccountSettingsScreen> createState() => _AccountSettingsScreenState();
}

class _AccountSettingsScreenState extends State<AccountSettingsScreen> {
  static const purple = Color(0xFF5146C8);
  bool _loading = true;
  bool _saving = false;
  String? _error;
  Map<String, dynamic> _all = {};
  Map<String, dynamic> _values = {};

  String get _key => switch (widget.section) {
        SettingsSection.preferences => 'preferences',
        SettingsSection.safety => 'safety',
        SettingsSection.notifications => 'notifications',
      };

  String get _title => switch (widget.section) {
        SettingsSection.preferences => 'Travel Preferences',
        SettingsSection.safety => 'Safety Settings',
        SettingsSection.notifications => 'Notifications',
      };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final saved = await authService.getSettings();
      if (!mounted) return;
      setState(() {
        _all = saved;
        final data = saved[_key];
        _values = data is Map ? Map<String, dynamic>.from(data) : {};
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _error = error.toString();
        _loading = false;
      });
    }
  }

  Future<void> _save() async {
    setState(() => _saving = true);
    try {
      final updated = {..._all, _key: _values};
      await authService.updateSettings(updated);
      if (!mounted) return;
      setState(() { _all = updated; _saving = false; });
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Settings saved')),
      );
    } catch (error) {
      if (!mounted) return;
      setState(() => _saving = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not save settings: $error')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      appBar: AppBar(title: Text(_title), backgroundColor: Theme.of(context).colorScheme.surface),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: purple))
          : _error != null
              ? Center(child: Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(mainAxisSize: MainAxisSize.min, children: [
                    Text('Unable to load settings. $_error', textAlign: TextAlign.center),
                    const SizedBox(height: 12),
                    ElevatedButton(onPressed: () { setState(() { _loading = true; _error = null; }); _load(); }, child: const Text('Retry')),
                  ]),
                ))
              : ListView(padding: const EdgeInsets.all(20), children: [
                  ..._buildControls(),
                  const SizedBox(height: 20),
                  SizedBox(height: 50, child: ElevatedButton(
                    onPressed: _saving ? null : _save,
                    style: ElevatedButton.styleFrom(backgroundColor: purple, foregroundColor: Colors.white),
                    child: _saving ? const CircularProgressIndicator() : const Text('Save settings'),
                  )),
                ]),
    );
  }

  List<Widget> _buildControls() => switch (widget.section) {
        SettingsSection.preferences => _preferences(),
        SettingsSection.safety => _safety(),
        SettingsSection.notifications => _notifications(),
      };

  List<Widget> _preferences() => [
        _choice('Preferred travel style', 'style',
            ['Adventure', 'Relaxation', 'Luxury', 'Budget', 'Family', 'Solo']),
        const SizedBox(height: 14),
        const Text('Interests', style: TextStyle(fontWeight: FontWeight.bold)),
        ...['Nature', 'Adventure', 'Beaches', 'Culture', 'Food', 'Shopping'].map((value) {
          final selected = List<String>.from(_values['interests'] ?? const <String>[]);
          return CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            activeColor: purple,
            title: Text(value),
            value: selected.contains(value),
            onChanged: (enabled) => setState(() {
              if (enabled == true) { selected.add(value); } else { selected.remove(value); }
              _values['interests'] = selected;
            }),
          );
        }),
        _choice('Preferred budget category', 'budget', ['Budget', 'Moderate', 'Premium', 'Luxury']),
        _choice('Preferred trip type', 'trip_type', ['Solo', 'Couple', 'Family', 'Friends', 'Group']),
      ];

  Widget _choice(String label, String key, List<String> choices) => Card(
        color: Theme.of(context).colorScheme.surface,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 7),
          child: DropdownButtonFormField<String>(
            initialValue: choices.contains(_values[key]) ? _values[key] as String : null,
            decoration: InputDecoration(labelText: label, border: InputBorder.none),
            items: choices.map((value) => DropdownMenuItem(value: value, child: Text(value))).toList(),
            onChanged: (value) => setState(() => _values[key] = value),
          ),
        ),
      );

  List<Widget> _safety() => [
        const Card(child: Padding(padding: EdgeInsets.all(14), child: Text(
          'Emergency calls and SOS alerts are not connected to a service. Contact local emergency services directly when needed. Emergency contacts are entered manually; TravelMind does not access your contacts. Profile and trip visibility are saved as preferences, but public sharing is not currently available.',
        ))),
        Card(color: Theme.of(context).colorScheme.surface, child: ListTile(
          title: const Text('Emergency contact'),
          subtitle: Text((_values['emergency_contact'] as Map?)?['name']?.toString() ?? 'Not set'),
          trailing: const Icon(Icons.edit_outlined, color: purple),
          onTap: _editEmergencyContact,
        )),
        _toggle('Profile visible to other users', 'profile_visible'),
        _toggle('Trips visible to other users', 'trips_visible'),
        _toggle('I usually travel solo', 'prefers_solo_travel'),
        _toggle('I usually travel with a group', 'prefers_group_travel'),
        SwitchListTile(
          activeThumbColor: purple,
          title: const Text('Allow location sharing'),
          subtitle: const Text('This only stores your preference. TravelMind does not currently share live location.'),
          value: _values['location_sharing'] == true,
          onChanged: (value) async {
            if (value) {
              final allow = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
                title: const Text('Enable location sharing preference?'),
                content: const Text('No live location service is configured. This saves your preference only.'),
                actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')), TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Continue'))],
              ));
              if (allow != true) return;
            }
            setState(() => _values['location_sharing'] = value);
          },
        ),
      ];

  Widget _toggle(String label, String key) => SwitchListTile(
        activeThumbColor: purple,
        title: Text(label),
        value: _values[key] == true,
        onChanged: (value) => setState(() => _values[key] = value),
      );

  Future<void> _editEmergencyContact() async {
    final old = _values['emergency_contact'] as Map?;
    final name = TextEditingController(text: old?['name']?.toString());
    final phone = TextEditingController(text: old?['phone']?.toString());
    final result = await showDialog<Map<String, String>?>(context: context, builder: (context) => AlertDialog(
      title: const Text('Emergency contact'),
      content: Column(mainAxisSize: MainAxisSize.min, children: [
        TextField(controller: name, decoration: const InputDecoration(labelText: 'Name')),
        TextField(controller: phone, keyboardType: TextInputType.phone, decoration: const InputDecoration(labelText: 'Phone')),
      ]),
      actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')), TextButton(onPressed: () => Navigator.pop(context, {'name': name.text.trim(), 'phone': phone.text.trim()}), child: const Text('Save'))],
    ));
    name.dispose(); phone.dispose();
    if (result != null) setState(() => _values['emergency_contact'] = result);
  }

  List<Widget> _notifications() => [
        const Card(child: Padding(padding: EdgeInsets.all(14), child: Text(
          'These preferences are saved to your account. Push delivery is unavailable because this project has no Firebase Cloud Messaging configuration.',
        ))),
        _toggle('Trip reminders', 'trip_reminders'),
        _toggle('Travel updates', 'travel_updates'),
        _toggle('Weather notifications', 'weather_notifications'),
        _toggle('Safety notifications', 'safety_notifications'),
        _toggle('General app notifications', 'general_notifications'),
      ];
}
