# LinguaSwitch: menu commands, the one-press voice test, and the settings.
# Copyright (C) 2026 The LinguaSwitch project. GPL-2.0-or-later, the same licence as NVDA.
"""LinguaSwitch's commands and its settings dialog.

The settings say, for each script, which synthesizer reads it, which of that
synthesizer's voices, and which language of the script it is. Everything listed
there is something NVDA actually has; nothing is chosen by looking for a
particular synthesizer.

The settings are a dialog of LinguaSwitch's own, made of standard controls and
opened from the Tools menu. It does not go through NVDA's settings framework,
so it opens the same way whatever else is installed, and a fault in it can never
take NVDA's own settings dialog down with it.
"""

import globalPluginHandler
import gui
import logHandler
import scriptHandler
import speech
import synthDriverHandler
import ui
import wx

from synthDrivers.lingua import engines, langs, routes

log = logHandler.log

NOT_ACTIVE = (
	"LinguaSwitch is not the voice NVDA is using yet. "
	"The list of synthesizers is opening now. "
	"Choose LinguaSwitch and press Enter, then run the test again. "
	"To go back to your old voice, open the same list and choose it."
)

HELP = (
	"LinguaSwitch reads each language with its own voice. "
	"Choose LinguaSwitch in the list of synthesizers, NVDA control S. "
	"Then open the NVDA menu, Tools, LinguaSwitch, Test every language, "
	"or press NVDA control alt L. "
	"Every script, English included, is read with the synthesizer, voice and language "
	"you choose in the NVDA menu, Tools, LinguaSwitch, LinguaSwitch settings. "
	"Until you change them, English keeps the voice you already had, and every other "
	"language is read with eSpeak NG. "
	"Where one script is used by several languages, the language can also be changed "
	"from the same menu with Language for a script: press it until you hear the one you want. "
	"If a voice cannot start, LinguaSwitch says so out loud and reads that script with eSpeak NG. "
	"To go back to your old voice, press NVDA control S and choose it."
)

# Menu ids, so every item is bound by its own id rather than by an object.
ID_TEST = 9101
ID_TEST_ALL = 9102
ID_STATUS = 9103
ID_SETTINGS = 9104
ID_HELP = 9105
ID_SCRIPT_BASE = 9200

DEFAULT_VOICE_LABEL = "The synthesizer's own voice"

# The scripts in the order the settings list them: English first, then the two
# Rosh reads most, then the rest by name.
FIRST_SCRIPTS = ("latin", "devanagari", "arabic")


def _active_lingua():
	synth = synthDriverHandler.getSynth()
	if synth is not None and getattr(synth, "name", "") == "lingua":
		return synth
	return None


def _clear_the_queue():
	"""Drop anything stuck waiting, so the test is heard even after a jam."""
	for name in ("cancelSpeech", "cancel"):
		func = getattr(speech, name, None)
		if not callable(func):
			continue
		try:
			func()
			return
		except Exception:
			log.error("LinguaSwitch: %s failed" % name, exc_info=True)


def _script_order():
	first = [name for name in FIRST_SCRIPTS if name in langs.SCRIPTS]
	rest = sorted(
		(name for name in langs.SCRIPTS if name not in first),
		key=lambda name: langs.script_name(name),
	)
	return first + rest


class SettingsDialog(wx.Dialog):
	"""One script at a time: which synthesizer, which voice, which language."""

	def __init__(self, parent=None):
		super().__init__(parent, title="LinguaSwitch settings")
		self._scripts = {}
		self._order = []
		self._drivers = []
		self._voiceIds = [None]
		self._voiceCache = {}
		self._current = None
		self._build()
		self._load()

	# Building it

	def _build(self):
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		intro = wx.StaticText(
			self,
			label=(
				"Choose a script, then the synthesizer, the voice and the language it is read with. "
				"Only what is installed in NVDA is listed. Press OK to use the choice."
			),
		)
		try:
			intro.Wrap(480)
		except Exception:
			pass
		mainSizer.Add(intro, flag=wx.ALL, border=10)
		grid = wx.FlexGridSizer(0, 2, 10, 10)
		grid.AddGrowableCol(1, 1)
		self.scriptChoice = self._addChoice(grid, "Script", [])
		self.driverChoice = self._addChoice(grid, "Synthesizer", [])
		self.voiceChoice = self._addChoice(grid, "Voice", [])
		self.languageChoice = self._addChoice(grid, "Language", [])
		mainSizer.Add(grid, flag=wx.ALL | wx.EXPAND, border=10)
		try:
			buttons = self.CreateButtonSizer(wx.OK | wx.CANCEL)
		except Exception:
			buttons = None
		if buttons is not None:
			mainSizer.Add(buttons, flag=wx.ALL | wx.EXPAND, border=10)
		self.SetSizer(mainSizer)
		try:
			self.Fit()
			self.CentreOnScreen()
		except Exception:
			log.warning("LinguaSwitch: could not size the settings dialog", exc_info=True)
		self.scriptChoice.Bind(wx.EVT_CHOICE, self._on_script)
		self.driverChoice.Bind(wx.EVT_CHOICE, self._on_driver)
		self.voiceChoice.Bind(wx.EVT_CHOICE, self._on_voice)
		self.languageChoice.Bind(wx.EVT_CHOICE, self._on_language)

	def _addChoice(self, grid, label, choices):
		"""A label and a list, with the label named to the screen reader as well."""
		labelControl = wx.StaticText(self, label="%s:" % label)
		choice = wx.Choice(self, choices=list(choices))
		try:
			choice.SetName(label)
		except Exception:
			pass
		grid.Add(labelControl, flag=wx.ALIGN_CENTER_VERTICAL)
		grid.Add(choice, flag=wx.EXPAND)
		return choice

	# What is there to choose from

	def _load(self):
		"""Read what each script is set to, and what NVDA has installed."""
		previous = engines.ESPEAK
		try:
			previous = engines.previous_synth()
		except Exception:
			log.error("LinguaSwitch: could not read the current synthesizer", exc_info=True)
		synth = _active_lingua()
		try:
			if synth is not None:
				self._scripts = synth.scripts
			else:
				self._scripts = routes.load(previous)
		except Exception:
			log.error("LinguaSwitch: could not read the saved settings", exc_info=True)
			self._scripts = routes.default_scripts(previous)
		self._order = _script_order()
		try:
			self._drivers = engines.installed_drivers()
		except Exception:
			log.error("LinguaSwitch: could not list the synthesizers", exc_info=True)
			self._drivers = []
		if not self._drivers:
			self._drivers = [(engines.ESPEAK, engines.ESPEAK_LABEL)]
		self.scriptChoice.Set([langs.script_name(name) for name in self._order])
		self.scriptChoice.SetSelection(0)
		self._show_script(self._order[0])
		try:
			self.scriptChoice.SetFocus()
		except Exception:
			pass

	# What the controls show

	def _chosen_script(self):
		index = self.scriptChoice.GetSelection()
		if 0 <= index < len(self._order):
			return self._order[index]
		return self._order[0]

	def _show_script(self, script):
		self._current = script
		route = self._scripts.get(script) or {}
		names = [name for name, label in self._drivers]
		self.driverChoice.Set([label for name, label in self._drivers])
		driver = route.get("driver") or engines.ESPEAK
		index = names.index(driver) if driver in names else 0
		self.driverChoice.SetSelection(index if names else -1)
		self._show_voices(names[index] if names else None, route.get("voice"))
		choices = list(langs.choices(script))
		self.languageChoice.Set([langs.choice_name(code) for code in choices])
		language = route.get("language") or choices[0]
		self.languageChoice.SetSelection(choices.index(language) if language in choices else 0)

	def _show_voices(self, driver, voice):
		voices = {}
		if driver:
			if driver in self._voiceCache:
				voices = self._voiceCache[driver]
			else:
				try:
					voices = engines.driver_voices(driver)
				except Exception:
					log.error("LinguaSwitch: could not read the voices of %s" % driver, exc_info=True)
					voices = {}
				self._voiceCache[driver] = voices
		ids = [None] + list(voices)
		labels = [DEFAULT_VOICE_LABEL] + [voices[key] for key in voices]
		if voice and voice not in voices:
			ids.append(voice)
			labels.append("%s, no longer installed" % voice)
		self._voiceIds = ids
		self.voiceChoice.Set(labels)
		self.voiceChoice.SetSelection(ids.index(voice) if voice in ids else 0)

	def _collect(self, script):
		"""Take what the controls show for one script into the settings."""
		names = [name for name, label in self._drivers]
		index = self.driverChoice.GetSelection()
		driver = names[index] if 0 <= index < len(names) else engines.ESPEAK
		index = self.voiceChoice.GetSelection()
		voice = self._voiceIds[index] if 0 <= index < len(self._voiceIds) else None
		choices = list(langs.choices(script))
		index = self.languageChoice.GetSelection()
		language = choices[index] if 0 <= index < len(choices) else choices[0]
		self._scripts[script] = {"driver": driver, "voice": voice, "language": language}
		return self._scripts[script]

	# What happens when something is changed

	def _on_script(self, evt=None):
		if self._current:
			self._collect(self._current)
		self._show_script(self._chosen_script())

	def _on_voice(self, evt=None):
		if self._current:
			self._collect(self._current)

	def _on_driver(self, evt=None):
		script = self._current or self._chosen_script()
		names = [name for name, label in self._drivers]
		index = self.driverChoice.GetSelection()
		driver = names[index] if 0 <= index < len(names) else engines.ESPEAK
		# Another synthesizer's voices are different ones, so its own voice is used.
		self._show_voices(driver, None)
		route = self._scripts.get(script) or {}
		self._scripts[script] = {
			"driver": driver,
			"voice": None,
			"language": route.get("language") or langs.choices(script)[0],
		}

	def _on_language(self, evt=None):
		script = self._current or self._chosen_script()
		before = dict(self._scripts.get(script) or {})
		route = self._collect(script)
		if route.get("voice") == routes.default_voice(before.get("driver"), before.get("language")):
			# The voice was still the language's own, so it follows the language.
			route["voice"] = routes.default_voice(route.get("driver"), route.get("language"))
			self._show_voices(route.get("driver"), route.get("voice"))

	# Saving

	def apply(self):
		"""Save what was chosen, and say whether it worked."""
		if self._current:
			self._collect(self._current)
		synth = _active_lingua()
		saved = False
		try:
			if synth is not None:
				saved = synth.apply_scripts(self._scripts)
			else:
				saved = routes.save(self._scripts)
		except Exception:
			log.error("LinguaSwitch: could not save the settings", exc_info=True)
			saved = False
		if saved:
			log.info("LinguaSwitch: the settings were saved")
			ui.message("LinguaSwitch settings saved.")
		else:
			log.warning("LinguaSwitch: the settings were changed but not written to disk")
			ui.message("LinguaSwitch could not save its settings. The NVDA log has the reason.")


def open_settings():
	"""Open the settings dialog, and never leave the person with silence."""
	dialog = None
	parent = None
	try:
		parent = gui.mainFrame
	except Exception:
		parent = None
	try:
		dialog = SettingsDialog(parent)
	except Exception:
		log.error("LinguaSwitch: could not build the settings dialog", exc_info=True)
		ui.message("LinguaSwitch could not open its settings. The NVDA log has the reason.")
		return
	try:
		result = dialog.ShowModal()
	except Exception:
		log.error("LinguaSwitch: the settings dialog failed while it was open", exc_info=True)
		ui.message("LinguaSwitch could not open its settings. The NVDA log has the reason.")
		result = None
	if result == wx.ID_OK:
		try:
			dialog.apply()
		except Exception:
			log.error("LinguaSwitch: could not save the settings", exc_info=True)
			ui.message("LinguaSwitch could not save its settings. The NVDA log has the reason.")
	try:
		dialog.Destroy()
	except Exception:
		pass


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = _("LinguaSwitch")

	def __init__(self):
		super().__init__()
		self._menu = None
		self._script_menu = None
		self._script_items = {}
		self._build_menu()

	def _build_menu(self):
		try:
			tools_menu = gui.mainFrame.sysTrayIcon.toolsMenu
		except Exception:
			log.error("LinguaSwitch: no Tools menu to add to", exc_info=True)
			return
		menu = wx.Menu()
		menu.Append(ID_TEST, _("Test every language"))
		menu.Append(ID_TEST_ALL, _("Test every language eSpeak has"))
		menu.Append(ID_STATUS, _("What LinguaSwitch is using"))
		menu.AppendSeparator()
		script_menu = wx.Menu()
		for index, script in enumerate(langs.multi_choice_scripts()):
			item_id = ID_SCRIPT_BASE + index
			item = script_menu.Append(item_id, self._script_label(script))
			self._script_items[item_id] = (script, item)
		menu.AppendSubMenu(script_menu, _("Language for a script"))
		menu.AppendSeparator()
		menu.Append(ID_SETTINGS, _("LinguaSwitch settings..."))
		menu.Append(ID_HELP, _("How to use LinguaSwitch"))
		# One handler per menu, so an item is found by its id whatever happens
		# to the objects behind it.
		menu.Bind(wx.EVT_MENU, self._on_menu)
		script_menu.Bind(wx.EVT_MENU, self._on_menu)
		tools_menu.AppendSubMenu(menu, _("LinguaSwitch"))
		self._menu = menu
		self._script_menu = script_menu

	def terminate(self):
		try:
			if self._menu is not None:
				gui.mainFrame.sysTrayIcon.toolsMenu.Remove(self._menu)
		except Exception:
			pass
		super().terminate()

	@scriptHandler.script(
		description=_("Tests every language LinguaSwitch is set to read, one sentence each"),
		gesture="kb:NVDA+control+alt+l",
	)
	def script_testVoices(self, gesture):
		self._test()

	@scriptHandler.script(
		description=_("Says which voice LinguaSwitch is using for each language"),
		gesture="kb:NVDA+control+alt+s",
	)
	def script_status(self, gesture):
		self._status()

	def _on_menu(self, evt=None):
		"""Every item in the LinguaSwitch menu, by its id."""
		menu_id = evt.GetId() if evt is not None else None
		try:
			if menu_id == ID_TEST:
				self._test()
			elif menu_id == ID_TEST_ALL:
				self._test(every=True)
			elif menu_id == ID_STATUS:
				self._status()
			elif menu_id == ID_SETTINGS:
				self._on_settings()
			elif menu_id == ID_HELP:
				ui.message(HELP)
			elif menu_id in self._script_items:
				script, item = self._script_items[menu_id]
				self._cycle(script, item)
			elif evt is not None:
				evt.Skip()
		except Exception:
			log.error("LinguaSwitch: a menu command failed", exc_info=True)
			ui.message(_("LinguaSwitch could not do that."))

	def _on_test(self, evt=None):
		self._test()

	def _on_test_all(self, evt=None):
		self._test(every=True)

	def _on_status(self, evt=None):
		self._status()

	def _on_help(self, evt=None):
		ui.message(HELP)

	def _on_settings(self, evt=None):
		"""Open the settings dialog once the menu has closed."""
		log.info("LinguaSwitch: the settings were asked for")
		try:
			wx.CallAfter(open_settings)
		except Exception:
			log.error("LinguaSwitch: could not call the settings dialog", exc_info=True)
			open_settings()

	def _test(self, every=False):
		log.info("LinguaSwitch: the test command was called")
		try:
			synth = _active_lingua()
			if synth is None:
				ui.message(NOT_ACTIVE)
				wx.CallAfter(gui.mainFrame.onSelectSynthesizerCommand, None)
				return
			_clear_the_queue()
			ui.message(synth.all_test_text() if every else synth.test_text())
		except Exception:
			log.error("LinguaSwitch: the test command failed", exc_info=True)
			ui.message(_("LinguaSwitch could not run the test."))

	def _status(self):
		synth = _active_lingua()
		if synth is None:
			ui.message(NOT_ACTIVE)
			return
		ui.message(synth.status_text())

	# Which language a script is read in

	def _script_label(self, script):
		return _("%s script") % langs.script_name(script)

	def _cycle(self, script, item):
		"""Move to the next language for a script, and say where we landed."""
		choices = langs.choices(script)
		synth = _active_lingua()
		if synth is not None:
			current = synth.script_language(script)
		else:
			scripts = routes.load(engines.previous_synth())
			current = (scripts.get(script) or {}).get("language") or choices[0]
		index = choices.index(current) if current in choices else 0
		chosen = choices[(index + 1) % len(choices)]
		if synth is not None:
			synth.set_script_language(script, chosen)
		else:
			scripts = routes.load(engines.previous_synth())
			route = scripts.get(script) or {}
			route["language"] = chosen
			if route.get("voice") == routes.default_voice(route.get("driver"), current):
				route["voice"] = routes.default_voice(route.get("driver"), chosen)
			scripts[script] = route
			routes.save(scripts)
		try:
			item.SetLabel(_("%s script: %s") % (langs.script_name(script), langs.choice_name(chosen)))
		except Exception:
			log.warning("LinguaSwitch: could not relabel the menu item", exc_info=True)
		following = choices[(index + 2) % len(choices)]
		ui.message(
			"%s script: %s, %d of %d. Press again for %s."
			% (
				langs.script_name(script),
				langs.choice_name(chosen),
				(index + 1) % len(choices) + 1,
				len(choices),
				langs.choice_name(following),
			),
		)
