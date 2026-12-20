import 'package:flutter/material.dart';
import '../../main.dart' show currentUser, authService;
import '../../services/theme_service.dart';
import '../auth/login_screen.dart';
import '../language/language_selection_screen.dart';
import '../saved/saved_trips_screen.dart';
import 'account_settings_screen.dart';

class ProfileScreen extends StatelessWidget {
  const ProfileScreen({super.key});

  static const Color primary = Color(0xFF5146C8);
  static const Color darkBlue = Color(0xFF17165C);

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Theme.of(context).scaffoldBackgroundColor,
        appBar: AppBar(title: Text('My Profile', style: TextStyle(color: Theme.of(context).colorScheme.onSurface, fontWeight: FontWeight.bold)), backgroundColor: Theme.of(context).colorScheme.surface, elevation: 0),
        body: SafeArea(
          child: ValueListenableBuilder<Map<String, dynamic>?>(
            valueListenable: currentUser,
            builder: (context, user, _) => ListView(
              padding: const EdgeInsets.all(20),
              children: [
                Container(
                  padding: const EdgeInsets.all(22),
                  decoration: BoxDecoration(gradient: const LinearGradient(colors: [primary, Color(0xFF7770E8)]), borderRadius: BorderRadius.circular(22)),
                  child: Column(children: [
                    CircleAvatar(
                      radius: 43,
                      backgroundColor: Theme.of(context).colorScheme.surface,
                      backgroundImage: (user?['profile_image_url'] as String?)?.isNotEmpty == true
                          ? NetworkImage(user!['profile_image_url'] as String)
                          : null,
                      child: (user?['profile_image_url'] as String?)?.isNotEmpty == true
                          ? null
                          : const Icon(Icons.person_rounded, size: 48, color: primary),
                    ),
                    const SizedBox(height: 14),
                    Text(user?['name']?.toString() ?? 'Account', style: const TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.bold)),
                    const SizedBox(height: 5),
                    Text(user?['email']?.toString() ?? '', style: const TextStyle(color: Colors.white70, fontSize: 13)),
                    const SizedBox(height: 12),
                    OutlinedButton.icon(
                      onPressed: () => _editName(context, user?['name']?.toString() ?? ''),
                      icon: const Icon(Icons.edit_outlined, size: 17),
                      label: const Text('Edit name'),
                      style: OutlinedButton.styleFrom(foregroundColor: Colors.white, side: const BorderSide(color: Colors.white70)),
                    ),
                  ]),
                ),
                const SizedBox(height: 28),
                Text('Account Settings', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold, color: Theme.of(context).colorScheme.onSurface)),
                const SizedBox(height: 14),
                _option(context, 'My Trips', 'View and manage your saved trips', Icons.luggage_rounded, const SavedTripsScreen()),
                _option(context, 'Travel Preferences', 'Manage your travel interests', Icons.tune_rounded, const AccountSettingsScreen(section: SettingsSection.preferences)),
                _option(context, 'Safety Settings', 'Manage travel and privacy settings', Icons.shield_rounded, const AccountSettingsScreen(section: SettingsSection.safety)),
                _option(context, 'Language', 'Change application language', Icons.language_rounded, const LanguageSelectionScreen()),
                _option(context, 'Notifications', 'Manage notification preferences', Icons.notifications_none_rounded, const AccountSettingsScreen(section: SettingsSection.notifications)),
                _option(context, 'Appearance', 'Choose light, dark, or system theme', Icons.palette_outlined, const AppearanceSettingsScreen()),
                _option(context, 'Change Password', 'Update your account password', Icons.lock_outline_rounded, const ChangePasswordScreen()),
                _option(context, 'About TravelMind', 'Application information and technologies', Icons.info_outline_rounded, const AboutTravelMindScreen()),
                const SizedBox(height: 15),
                SizedBox(height: 52, child: OutlinedButton.icon(
                  onPressed: () => _logout(context),
                  icon: const Icon(Icons.logout_rounded, color: Colors.red),
                  label: const Text('Log Out', style: TextStyle(color: Colors.red, fontWeight: FontWeight.bold)),
                  style: OutlinedButton.styleFrom(side: const BorderSide(color: Colors.redAccent), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14))),
                )),
                const SizedBox(height: 25),
                const Center(child: Text('TravelMind v1.0.0', style: TextStyle(color: Colors.grey, fontSize: 12))),
              ],
            ),
          ),
        ),
      );

  Widget _option(BuildContext context, String title, String subtitle, IconData icon, Widget screen) => Container(
        margin: const EdgeInsets.only(bottom: 11),
        decoration: BoxDecoration(color: Theme.of(context).colorScheme.surface, borderRadius: BorderRadius.circular(15), border: Border.all(color: Theme.of(context).colorScheme.outlineVariant)),
        child: ListTile(
          contentPadding: const EdgeInsets.symmetric(horizontal: 15, vertical: 5),
          leading: Container(height: 43, width: 43, decoration: BoxDecoration(color: primary.withValues(alpha: 0.10), borderRadius: BorderRadius.circular(12)), child: Icon(icon, color: primary)),
          title: Text(title, style: TextStyle(fontWeight: FontWeight.bold, color: Theme.of(context).colorScheme.onSurface, fontSize: 14)),
          subtitle: Text(subtitle, style: const TextStyle(fontSize: 11, color: Colors.grey)),
          trailing: const Icon(Icons.arrow_forward_ios_rounded, size: 15, color: primary),
          onTap: () => Navigator.push(context, MaterialPageRoute(builder: (_) => screen)),
        ),
      );

  Future<void> _editName(BuildContext context, String currentName) async {
    final name = await showDialog<String>(
      context: context,
      builder: (_) => EditNameDialog(initialName: currentName),
    );
    if (name == null || name.length < 2 || !context.mounted) return;
    try {
      await authService.updateProfile(name: name);
      if (!context.mounted) return;
      final refreshedUser = await authService.getCurrentUser();
      if (!context.mounted) return;
      currentUser.value = refreshedUser;
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Profile updated')));
    } catch (error) {
      if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Could not update profile: $error')));
    }
  }

  Future<void> _logout(BuildContext context) async {
    final confirmed = await showDialog<bool>(context: context, builder: (context) => AlertDialog(
      title: const Text('Log out?'),
      content: const Text('You can sign back in later. Your saved trips will remain in your account.'),
      actions: [TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')), TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('Log Out'))],
    ));
    if (confirmed != true) return;
    await authService.logout();
    currentUser.value = null;
    if (!context.mounted) return;
    Navigator.of(context).pushAndRemoveUntil(MaterialPageRoute(builder: (_) => const LoginScreen()), (_) => false);
  }
}

class EditNameDialog extends StatefulWidget {
  final String initialName;
  const EditNameDialog({super.key, required this.initialName});

  @override
  State<EditNameDialog> createState() => _EditNameDialogState();
}

class _EditNameDialogState extends State<EditNameDialog> {
  late final TextEditingController _controller;
  String? _error;

  @override
  void initState() {
    super.initState();
    _controller = TextEditingController(text: widget.initialName);
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
        title: const Text('Edit your name'),
        content: TextField(
          controller: _controller,
          autofocus: true,
          maxLength: 100,
          onChanged: (_) { if (_error != null) setState(() => _error = null); },
          decoration: InputDecoration(labelText: 'Name', errorText: _error),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () {
              final name = _controller.text.trim();
              if (name.length < 2) {
                setState(() => _error = 'Name must contain at least 2 characters');
                return;
              }
              Navigator.pop(context, name);
            },
            child: const Text('Save'),
          ),
        ],
      );
}

class AppearanceSettingsScreen extends StatelessWidget {
  const AppearanceSettingsScreen({super.key});
  static const purple = Color(0xFF5146C8);

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Appearance')),
        body: ValueListenableBuilder<ThemeMode>(
          valueListenable: ThemeService.mode,
          builder: (context, selected, _) => RadioGroup<ThemeMode>(
            groupValue: selected,
            onChanged: (mode) {
              if (mode != null) ThemeService.setMode(mode);
            },
            child: Column(children: [
              for (final entry in const [
                (ThemeMode.light, 'Light Mode'),
                (ThemeMode.dark, 'Dark Mode'),
                (ThemeMode.system, 'System Default'),
              ])
                RadioListTile<ThemeMode>(
                  title: Text(entry.$2),
                  value: entry.$1,
                  activeColor: purple,
                ),
            ]),
          ),
        ),
      );
}

class AboutTravelMindScreen extends StatelessWidget {
  const AboutTravelMindScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Theme.of(context).scaffoldBackgroundColor,
        appBar: AppBar(title: const Text('About TravelMind')),
        body: ListView(padding: const EdgeInsets.all(20), children: [
          const SizedBox(height: 8),
          const Icon(Icons.travel_explore_rounded, size: 64, color: Color(0xFF5146C8)),
          const SizedBox(height: 12),
          Text('TravelMind', textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.bold)),
          Text('Plan. Connect. Travel Safely.', textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 24),
          _aboutSection(context, 'About TravelMind', 'TravelMind brings trip planning, destination discovery and practical travel tools together to help you prepare for journeys with confidence.'),
          _aboutSection(context, 'Our Purpose', 'Make it easier to turn travel ideas into practical plans, find places to explore and keep useful trip information together.'),
          _aboutSection(context, 'Key Features', 'AI trip planning and personalized recommendations; budget-aware itineraries; destination exploration and popular Indian destinations; mood-based planning; solo and group travel companionship; maps, route and weather information; packing assistance; 360° destination views; saved trips; multilingual support; and travel safety preferences.'),
          _aboutSection(context, 'Our Mission', 'Help every traveller plan thoughtfully, discover new places and travel with useful information at hand.'),
          _aboutSection(context, 'Why Choose TravelMind', 'Plan around your dates, budget, interests and travel style. Keep generated itineraries and account preferences available when you return.'),
          const SizedBox(height: 8),
          Text('Version 1.0.0', textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodySmall),
        ]),
      );

  Widget _aboutSection(BuildContext context, String title, String description) => Card(
        margin: const EdgeInsets.only(bottom: 12),
        child: Padding(padding: const EdgeInsets.all(16), child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: Theme.of(context).textTheme.titleMedium?.copyWith(color: const Color(0xFF5146C8), fontWeight: FontWeight.bold)),
            const SizedBox(height: 7),
            Text(description),
          ],
        )),
      );
}

class ChangePasswordScreen extends StatefulWidget {
  const ChangePasswordScreen({super.key});
  @override
  State<ChangePasswordScreen> createState() => _ChangePasswordScreenState();
}

class _ChangePasswordScreenState extends State<ChangePasswordScreen> {
  final _formKey = GlobalKey<FormState>();
  final _current = TextEditingController();
  final _next = TextEditingController();
  final _confirm = TextEditingController();
  bool _loading = false;

  @override
  void dispose() { _current.dispose(); _next.dispose(); _confirm.dispose(); super.dispose(); }

  @override
  Widget build(BuildContext context) {
    final isGoogle = currentUser.value?['auth_provider'] == 'google';
    return Scaffold(
      appBar: AppBar(title: const Text('Change Password')),
      body: isGoogle
          ? const Center(child: Padding(padding: EdgeInsets.all(24), child: Text('This account uses Google sign-in and does not have a TravelMind password to change.', textAlign: TextAlign.center)))
          : Form(key: _formKey, child: ListView(padding: const EdgeInsets.all(22), children: [
              _field(_current, 'Current password'),
              _field(_next, 'New password'),
              _field(_confirm, 'Confirm new password'),
              const SizedBox(height: 20),
              ElevatedButton(onPressed: _loading ? null : _submit, child: _loading ? const CircularProgressIndicator() : const Text('Update password')),
            ])),
    );
  }

  Widget _field(TextEditingController controller, String label) => Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: TextFormField(
          controller: controller,
          obscureText: true,
          decoration: InputDecoration(labelText: label, border: const OutlineInputBorder()),
          validator: (value) {
            if (value == null || value.isEmpty) return 'Required';
            if (identical(controller, _next) && value.length < 8) return 'Use at least 8 characters';
            if (identical(controller, _confirm) && value != _next.text) return 'Passwords do not match';
            return null;
          },
        ),
      );

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _loading = true);
    try {
      await authService.changePassword(currentPassword: _current.text, newPassword: _next.text);
      if (mounted) { ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Password changed'))); Navigator.pop(context); }
    } catch (error) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Could not change password: $error')));
    } finally { if (mounted) setState(() => _loading = false); }
  }
}
