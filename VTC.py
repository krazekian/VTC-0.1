import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
import threading
import time
import json
import os
import sys
import winsound
import ctypes

import speech_recognition as sr
from pynput.keyboard import Controller, Key
import keyboard as kb
import pyperclip
import numpy as np
import sounddevice as sd
import pyttsx3

class VoiceToChat:
    def __init__(self):
        # -----------------------------
        # Settings
        # -----------------------------
        self.SETTINGS_FILE = "settings.json"
        self.default_settings = {
            "toggle_key": "f8",
            "start_key": "/",
            "clear_key": "f7",
            "stack_messages": False,
            "voice_feedback": False
        }
        
        self.settings = self.load_settings()
        
        # -----------------------------
        # Components
        # -----------------------------
        self.recognizer = sr.Recognizer()
        self.recognizer.pause_threshold = 1.2
        self.keyboard_controller = Controller()
        
        # -----------------------------
        # State
        # -----------------------------
        self.active = False
        self.exit_flag = False
        self.message_buffer = ""
        
        # -----------------------------
        # GUI Variables (will be set in start_gui)
        # -----------------------------
        self.root = None
        self.status_var = None
        self.toggle_key_entry = None
        self.start_key_entry = None
        self.clear_key_entry = None
        self.stack_var = None
        self.stack_checkbox = None
        self.voice_feedback_var = None
        self.voice_feedback_checkbox = None
        
        # -----------------------------
        # Sound Effects
        # -----------------------------
        self.SPECIAL_KEY_MAP = {
            "enter": Key.enter, "return": Key.enter,
            "backspace": Key.backspace,
            "tab": Key.tab,
            "esc": Key.esc, "escape": Key.esc,
            "up": Key.up, "down": Key.down, "left": Key.left, "right": Key.right,
            "shift": Key.shift, "ctrl": Key.ctrl, "alt": Key.alt,
            "f1": Key.f1, "f2": Key.f2, "f3": Key.f3, "f4": Key.f4,
            "f5": Key.f5, "f6": Key.f6, "f7": Key.f7, "f8": Key.f8,
            "f9": Key.f9, "f10": Key.f10, "f11": Key.f11, "f12": Key.f12,
        }
    
    def load_settings(self):
        if os.path.exists(self.SETTINGS_FILE):
            with open(self.SETTINGS_FILE, "r") as f:
                return json.load(f)
        return self.default_settings.copy()
    
    def save_settings(self):
        with open(self.SETTINGS_FILE, "w") as f:
            json.dump(self.settings, f, indent=4)
    
    # -----------------------------
    # Sound Effects
    # -----------------------------
    def beep_on(self):
        for freq in range(600, 1000, 100):
            winsound.Beep(freq, 100)

    def beep_off(self):
        for freq in range(1000, 600, -100):
            winsound.Beep(freq, 100)

    def play_tone(self, freq, duration=0.2, volume=0.5):
        t = np.linspace(0, duration, int(44100*duration), False)
        tone = np.sin(freq * 2 * np.pi * t) * volume
        sd.play(tone.astype(np.float32), samplerate=44100)
        sd.wait()

    def ready_beep(self):
        self.play_tone(800, 0.2)

    def failure_beep(self):
        self.play_tone(400, 0.2)

    def clear_beep(self):
        self.play_tone(1200, 0.2)

    def tts_speak(self, message):
        def speak():
            engine = pyttsx3.init()
            engine.say(message)
            engine.runAndWait()
        threading.Thread(target=speak, daemon=True).start()

    # -----------------------------
    # Key helpers
    # -----------------------------
    def to_pynput_key(self, name: str):
        keyname = (name or "").strip().lower()
        if keyname in self.SPECIAL_KEY_MAP:
            return self.SPECIAL_KEY_MAP[keyname]
        if len(keyname) == 1:
            return keyname
        return None

    def press_key_by_name(self, name: str, sleep_after: float = 0.025):
        key_obj = self.to_pynput_key(name)
        if key_obj is None:
            print(f"[WARN] Unknown key for press: {name!r}")
            return
        try:
            self.keyboard_controller.press(key_obj)
            self.keyboard_controller.release(key_obj)
            time.sleep(sleep_after)
        except Exception as e:
            print(f"[ERROR] Could not press {name!r}: {e}")

    def paste_clipboard(self):
        self.keyboard_controller.press(Key.ctrl)
        self.keyboard_controller.press('v')
        self.keyboard_controller.release('v')
        self.keyboard_controller.release(Key.ctrl)
        time.sleep(0.01)

    # -----------------------------
    # Core Functions
    # -----------------------------
    def send_text(self, text: str):
        if self.stack_var.get() and self.settings["start_key"].strip():
            if self.message_buffer:
                self.message_buffer += ". " + text
            else:
                self.message_buffer = text
            pyperclip.copy(self.message_buffer)
            self.ready_beep()
            if self.voice_feedback_var.get():
                self.tts_speak("You said: " + text)
            print(f"[STACKED] {self.message_buffer}")
        else:
            self.message_buffer = text
            pyperclip.copy(self.message_buffer)
            if self.settings["start_key"].strip():
                self.ready_beep()
                if self.voice_feedback_var.get():
                    self.tts_speak("You said: " + text)
                print(f"[INFO] Message ready to send: '{self.message_buffer}'")
            else:
                self.paste_clipboard()
                self.press_key_by_name("enter")
                self.message_buffer = ""
                print("[INFO] Message automatically sent (no start key).")

    def on_start_key(self, event):
        if self.message_buffer.strip() and self.settings["start_key"].strip():
            time.sleep(0.01)
            self.paste_clipboard()
            self.press_key_by_name("enter")
            self.message_buffer = ""
            print("[INFO] Message sent and buffer cleared!")

    def clear_message(self):
        self.message_buffer = ""
        pyperclip.copy("")
        print("[INFO] Message buffer cleared!")
        self.clear_beep()

    def toggle_listening(self):
        self.active = not self.active
        if self.active:
            self.beep_on()
            self.status_var.set("Listening: ON")
            print("[Listening ON]")
        else:
            self.beep_off()
            self.status_var.set("Listening: OFF")
            print("[Listening OFF]")

    # -----------------------------
    # Voice listening
    # -----------------------------
    def listen_loop(self):
        with sr.Microphone() as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=1)
            while not self.exit_flag:
                if self.active:
                    try:
                        audio = self.recognizer.listen(source)
                        said = self.recognizer.recognize_google(audio)
                        if said.strip():
                            print(f"You said: {said}")
                            self.send_text(said)
                    except sr.UnknownValueError:
                        print("Didn't catch that.")
                        self.failure_beep()
                    except sr.RequestError as e:
                        print(f"Request failed; {e}")
                else:
                    time.sleep(0.1)

    # -----------------------------
    # GUI
    # -----------------------------
    def start_gui(self):
        # Set App User Model ID before creating the window
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VoiceToChat.App")
        except:
            pass
            
        self.root = tk.Tk()
        self.root.title("Voice To Chat")
        
        # Set window icon immediately after creation
        self.set_window_icon()

        self.set_window_icon()

        tabs = ttk.Notebook(self.root)
        tab_logs = ttk.Frame(tabs)
        tab_keys = ttk.Frame(tabs)
        tabs.add(tab_logs, text="Logs")
        tabs.add(tab_keys, text="Keybinds")
        tabs.pack(expand=1, fill="both")

        # Logs tab
        log_box = ScrolledText(tab_logs, height=20, width=70)
        log_box.pack(fill="both", expand=True, padx=6, pady=6)
        log_box.config(state=tk.DISABLED)
        sys.stdout = TextRedirector(log_box)

        self.status_var = tk.StringVar(value="Listening: OFF")
        ttk.Label(tab_logs, textvariable=self.status_var, font=("Segoe UI", 12)).pack(pady=6)
        ttk.Button(tab_logs, text="Toggle Listening", command=self.toggle_listening).pack(pady=4)

        # Keybinds tab
        def make_row(frame, label_text, initial_value):
            row = ttk.Frame(frame)
            row.pack(fill="x", padx=8, pady=4)
            ttk.Label(row, text=label_text, width=18, anchor="w").pack(side="left")
            entry = ttk.Entry(row)
            entry.insert(0, initial_value)
            entry.pack(side="left", padx=6, fill="x", expand=True)
            ttk.Button(row, text="Set Key", command=lambda: self.set_key_into(entry)).pack(side="left", padx=6)
            return entry

        self.toggle_key_entry = make_row(tab_keys, "Toggle Listening Key:", self.settings["toggle_key"])
        self.start_key_entry = make_row(tab_keys, "Chat Open Key:", self.settings["start_key"])
        self.clear_key_entry = make_row(tab_keys, "Clear Buffer Key:", self.settings["clear_key"])

        self.stack_var = tk.BooleanVar(value=self.settings["stack_messages"])
        self.stack_checkbox = ttk.Checkbutton(tab_keys, text="Stack Messages", variable=self.stack_var)
        self.stack_checkbox.pack(pady=6)

        self.voice_feedback_var = tk.BooleanVar(value=self.settings["voice_feedback"])
        self.voice_feedback_checkbox = ttk.Checkbutton(tab_keys, text="Voice Feedback", variable=self.voice_feedback_var)
        self.voice_feedback_checkbox.pack(pady=6)

        def update_checkbox_states():
            if not self.start_key_entry.get().strip():
                self.stack_var.set(False)
                self.stack_checkbox.state(["disabled"])
                self.voice_feedback_var.set(False)
                self.voice_feedback_checkbox.state(["disabled"])
            else:
                self.stack_checkbox.state(["!disabled"])
                self.voice_feedback_checkbox.state(["!disabled"])

        update_checkbox_states()

        ttk.Button(tab_keys, text="Save Settings",
                   command=lambda: [self.save_settings_to_file(), update_checkbox_states()]).pack(pady=8)

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.mainloop()

    def set_key_into(self, entry_widget):
        entry_widget.delete(0, tk.END)
        print("Press a key to set...")
        event = kb.read_event(suppress=True)
        if event.event_type == 'down':
            entry_widget.insert(0, event.name)
            print(f"Set to: {event.name}")

    def save_settings_to_file(self):
        try:
            kb.remove_all_hotkeys()
        except Exception:
            pass

        # Update settings dict
        self.settings["toggle_key"] = self.toggle_key_entry.get().strip()
        self.settings["start_key"] = self.start_key_entry.get().strip()
        self.settings["clear_key"] = self.clear_key_entry.get().strip()
        self.settings["stack_messages"] = self.stack_var.get()
        self.settings["voice_feedback"] = self.voice_feedback_var.get()

        # Register hotkeys
        try:
            kb.add_hotkey(self.settings["toggle_key"], self.toggle_listening)
            kb.add_hotkey(self.settings["clear_key"], self.clear_message)
            if self.settings["start_key"].strip():
                kb.on_press_key(self.settings["start_key"], self.on_start_key)
        except Exception as e:
            print(f"[WARN] Could not register hotkey: {e}")

        # Save to file
        self.save_settings()
        print("Settings saved!")
        print(f"Toggle: {self.settings['toggle_key']} | Start: {self.settings['start_key']} | Clear: {self.settings['clear_key']} | Stack: {self.settings['stack_messages']} | Voice: {self.settings['voice_feedback']}")

    def set_window_icon(self):
        """Set the window and taskbar icon with multiple fallback paths"""
        # Try multiple paths for the icon file
        icon_paths = [
            os.path.join(getattr(sys, '_MEIPASS', os.path.dirname(__name__)), "VTC.ico"),
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "VTC.ico"),
            os.path.join(os.path.dirname(sys.executable), "VTC.ico"),
            "VTC.ico"
        ]
        
        icon_path = None
        for path in icon_paths:
            if os.path.exists(path):
                icon_path = path
                break
        
        if icon_path:
            try:
                # Set window icon
                self.root.iconbitmap(icon_path)
                
                # Force taskbar icon update after window is fully created
                def set_icon_delayed():
                    try:
                        self.root.iconbitmap(icon_path)
                        # Also try setting the taskbar icon specifically
                        self.root.wm_iconbitmap(icon_path)
                        # Force a window update
                        self.root.update_idletasks()
                        # Try setting icon again after a longer delay
                        self.root.after(500, lambda: self.root.iconbitmap(icon_path))
                    except:
                        pass
                
                self.root.after(200, set_icon_delayed)
                    
            except Exception as e:
                print(f"[WARN] Could not set icon: {e}")
        else:
            print(f"[WARN] Icon file not found in any of these paths: {icon_paths}")

    def on_close(self):
        self.root.destroy()
        sys.exit(0)

    def run(self):
        # Register initial hotkeys
        try:
            kb.add_hotkey(self.settings["toggle_key"], self.toggle_listening)
            kb.add_hotkey(self.settings["clear_key"], self.clear_message)
            if self.settings["start_key"].strip():
                kb.on_press_key(self.settings["start_key"], self.on_start_key)
        except Exception:
            pass

        # Start threads
        threading.Thread(target=self.listen_loop, daemon=True).start()
        threading.Thread(target=self.start_gui, daemon=False).start()

# -----------------------------
# Logging redirect
# -----------------------------
class TextRedirector:
    def __init__(self, widget):
        self.widget = widget

    def write(self, s):
        self.widget.config(state=tk.NORMAL)
        self.widget.insert(tk.END, s)
        self.widget.see(tk.END)
        self.widget.config(state=tk.DISABLED)

    def flush(self): pass

# -----------------------------
# Startup
# -----------------------------
if __name__ == "__main__":
    app = VoiceToChat()
    app.run()
