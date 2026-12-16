import ctypes
import io
import json
import math
import os
import struct
import subprocess
import sys
import threading
import time
import urllib.request
import wave
import winsound
import customtkinter as ctk
import keyboard
import pymem
import pymem.process

# === KONFIGURACJA WERSJI I AUTO-UPDATERA ===
AKTUALNA_WERSJA = "5.4"
URL_VERSION_JSON = (
    "https://githubusercontent.com"
    + "Ferstil/supermarket-trainer/main/version.json"
)
# ===========================================

# === KONFIGURACJA POINTERÓW (UnityPlayer.dll) ===
NAZWA_PROCESU = "Supermarket Together.exe"
MODUL_BAZOWY = "UnityPlayer.dll"
ADRES_BAZOWY = 0x01CA4C18
BAZOWE_OFFSETY = [0x0, 0x5E30, 0x80, 0x100, 0x50, 0x8]

POINTERY = {
    "kasa": {"ostatni_offset": 0x508, "typ": "float"},
    "franczyza": {"ostatni_offset": 0x510, "typ": "int"},
    "timer": {"ostatni_offset": 0x51C, "typ": "float"},
}
# ================================================

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("green")

class ProTrainer(ctk.CTk):

  def __init__(self):
    super().__init__()

    self.title(f"SUPERMARKET TOGETHER // TRAINER v{AKTUALNA_WERSJA}")
    self.geometry("480x670")
    self.minsize(460, 610)
    self.configure(fg_color="#0b0c10")

    self.pm = None
    self.adres_startowy = None
    self.adres_bazy_gamedata = None
    self.w_pelni_polaczono = False
    self.kat_kolo = 0

    self.nowa_wersja_dostepna = None
    self.url_nowego_exe = None
    self.opis_aktualizacji = ""
    self.pobieranie_w_toku = False

    self.stan_etap_tekst = "Oczekiwanie na uruchomienie gry..."
    self.stan_etap_podtytul = "Uruchom Supermarket Together na Steam"
    self.stan_kasa_tekst = "--- $"
    self.stan_fran_tekst = "--- pkt"
    self.stan_timer_tekst = "--:--"

    self.zamrozenia = {
        "kasa": {"aktywne": False, "wartosc": 0.0},
        "franczyza": {"aktywne": False, "wartosc": 0},
        "timer": {"aktywne": False, "wartosc": 8.0},
    }

    self.tempo_czasu = 1.0
    self.ostatni_odczyt_timera = None

    self.bind_dodaj_kase = None
    self.bind_zamroz_kase = None
    self.bind_zamroz_czas = None
    self.nasluchiwanie_binda = None

    self.stworz_ekran_ladowania()
    self.stworz_interfejs()
    self.odswiez_bindy()

    self.pokaz_ekran_ladowania()

    threading.Thread(target=self.petla_w_tle, daemon=True).start()
    threading.Thread(target=self.sprawdz_aktualizacje, daemon=True).start()

    self.animuj_ladowanie()
    self.odswiez_ekran()

  def stworz_ekran_ladowania(self):
    self.frame_loading = ctk.CTkFrame(
        self, fg_color="#0b0c10", corner_radius=0
    )

    center_box = ctk.CTkFrame(
        self.frame_loading,
        fg_color="#14161d",
        corner_radius=18,
        border_width=1,
        border_color="#232734",
    )
    center_box.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.86)

    ctk.CTkLabel(
        center_box,
        text="SUPERMARKET TOGETHER",
        font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
        text_color="#ffffff",
    ).pack(pady=(26, 2))

    ctk.CTkLabel(
        center_box,
        text=f"EXTERNAL TRAINER v{AKTUALNA_WERSJA}",
        font=ctk.CTkFont(size=10, weight="bold"),
        text_color="#00e676",
    ).pack(pady=(0, 18))

    self.canvas_spinner = ctk.CTkCanvas(
        center_box,
        width=90,
        height=90,
        bg="#14161d",
        highlightthickness=0,
    )
    self.canvas_spinner.pack(pady=8)

    self.canvas_spinner.create_oval(
        12, 12, 78, 78, outline="#232734", width=6
    )
    self.luk_ladowania = self.canvas_spinner.create_arc(
        12,
        12,
        78,
        78,
        start=0,
        extent=110,
        outline="#00e676",
        width=6,
        style="arc",
    )

    self.lbl_load_tytul = ctk.CTkLabel(
        center_box,
        text="Oczekiwanie na uruchomienie gry...",
        font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        text_color="#ffffff",
        wraplength=330,
    )
    self.lbl_load_tytul.pack(pady=(14, 4))

    self.lbl_load_opis = ctk.CTkLabel(
        center_box,
        text="Uruchom Supermarket Together na Steam",
        font=ctk.CTkFont(size=12),
        text_color="#8b949e",
        wraplength=330,
    )
    self.lbl_load_opis.pack(pady=(0, 18))

    self.btn_update_load = ctk.CTkButton(
        center_box,
        text="⬇ DOSTĘPNA AKTUALIZACJA — KLIKNIJ ABY POBRAĆ",
        height=34,
        corner_radius=8,
        fg_color="#ff6d00",
        hover_color="#e65100",
        font=ctk.CTkFont(size=11, weight="bold"),
        command=self.rozpocznij_aktualizacje,
    )

  def animuj_ladowanie(self):
    if not self.w_pelni_polaczono:
      self.kat_kolo = (self.kat_kolo - 12) % 360
      self.canvas_spinner.itemconfig(self.luk_ladowania, start=self.kat_kolo)
      self.lbl_load_tytul.configure(text=self.stan_etap_tekst)
      self.lbl_load_opis.configure(text=self.stan_etap_podtytul)
    self.after(25, self.animuj_ladowanie)

  def pokaz_ekran_ladowania(self):
    if hasattr(self, "frame_main"):
      self.frame_main.pack_forget()
    self.frame_loading.pack(fill="both", expand=True)

  def pokaz_glowne_menu(self):
    self.frame_loading.pack_forget()
    self.frame_main.pack(fill="both", expand=True)
  def stworz_interfejs(self):
    self.frame_main = ctk.CTkFrame(self, fg_color="#0b0c10", corner_radius=0)

    self.header = ctk.CTkFrame(
        self.frame_main,
        fg_color="#14161d",
        corner_radius=14,
        border_width=1,
        border_color="#232734",
    )
    self.header.pack(fill="x", padx=18, pady=(18, 10))

    top_row = ctk.CTkFrame(self.header, fg_color="transparent")
    top_row.pack(fill="x", padx=16, pady=(12, 4))

    ctk.CTkLabel(
        top_row,
        text="SUPERMARKET TOGETHER",
        font=ctk.CTkFont(family="Segoe UI", size=17, weight="bold"),
        text_color="#ffffff",
    ).pack(side="left")

    self.btn_update_main = ctk.CTkButton(
        top_row,
        text="⬇ AKTUALIZUJ",
        width=110,
        height=24,
        corner_radius=6,
        fg_color="#ff6d00",
        hover_color="#e65100",
        font=ctk.CTkFont(size=10, weight="bold"),
        command=self.rozpocznij_aktualizacje,
    )

    self.lbl_badge_ver = ctk.CTkLabel(
        top_row,
        text=f"v{AKTUALNA_WERSJA} PRO",
        font=ctk.CTkFont(size=10, weight="bold"),
        text_color="#00e676",
        fg_color="#1b3326",
        corner_radius=6,
        padx=8,
        pady=2,
    )
    self.lbl_badge_ver.pack(side="right")

    self.lbl_status = ctk.CTkLabel(
        self.header,
        text="●  Połączono ze sklepem (Host)",
        font=ctk.CTkFont(size=12, weight="bold"),
        text_color="#00e676",
    )
    self.lbl_status.pack(anchor="w", padx=16, pady=(0, 12))

    self.tabs = ctk.CTkTabview(
        self.frame_main,
        fg_color="#14161d",
        corner_radius=14,
        border_width=1,
        border_color="#232734",
        segmented_button_fg_color="#0b0c10",
        segmented_button_selected_color="#00c853",
        segmented_button_selected_hover_color="#009624",
        segmented_button_unselected_color="#14161d",
        segmented_button_unselected_hover_color="#1f232e",
    )
    self.tabs.pack(fill="both", expand=True, padx=18, pady=(0, 10))

    tab_sklep = self.tabs.add("  Sklep & Punkty  ")
    tab_czas = self.tabs.add("  Zegar Dnia  ")
    tab_bindy = self.tabs.add("  Bindy & Pomoc  ")

    # ================= ZAKŁADKA 1: SKLEP & PUNKTY =================
    card_kasa = ctk.CTkFrame(
        tab_sklep,
        fg_color="#1a1d26",
        corner_radius=12,
        border_width=1,
        border_color="#2a2f3d",
    )
    card_kasa.pack(fill="x", padx=8, pady=(8, 8))

    kasa_top = ctk.CTkFrame(card_kasa, fg_color="transparent")
    kasa_top.pack(fill="x", padx=14, pady=(10, 0))
    ctk.CTkLabel(
        kasa_top,
        text="STAN KONTA SKLEPU",
        font=ctk.CTkFont(size=10, weight="bold"),
        text_color="#8b949e",
    ).pack(side="left")

    self.sw_kasa = ctk.CTkSwitch(
        kasa_top,
        text="Zamroź",
        font=ctk.CTkFont(size=11, weight="bold"),
        progress_color="#00e676",
        button_color="#ffffff",
        command=lambda: self.przelacz_zamrozenie("kasa", self.sw_kasa),
    )
    self.sw_kasa.pack(side="right")

    self.lbl_kasa = ctk.CTkLabel(
        card_kasa,
        text="--- $",
        font=ctk.CTkFont(family="Segoe UI", size=28, weight="bold"),
        text_color="#00e676",
    )
    self.lbl_kasa.pack(anchor="w", padx=14, pady=(0, 8))

    quick_kasa = ctk.CTkFrame(card_kasa, fg_color="transparent")
    quick_kasa.pack(fill="x", padx=14, pady=(0, 8))
    for kwota, opis in [
        (10000, "+10 000 $"),
        (50000, "+50 000 $"),
        (100000, "+100 000 $"),
    ]:
      ctk.CTkButton(
          quick_kasa,
          text=opis,
          height=28,
          corner_radius=6,
          fg_color="#232834",
          hover_color="#00c853",
          font=ctk.CTkFont(size=11, weight="bold"),
          command=lambda k=kwota: self.dodaj_wartosc("kasa", k),
      ).pack(side="left", fill="x", expand=True, padx=2)

    row_kasa = ctk.CTkFrame(card_kasa, fg_color="transparent")
    row_kasa.pack(fill="x", padx=14, pady=(0, 12))
    self.entry_kasa = ctk.CTkEntry(
        row_kasa,
        placeholder_text="Wpisz własną kwotę...",
        height=34,
        corner_radius=8,
        fg_color="#12141a",
        border_color="#2a2f3d",
    )
    self.entry_kasa.insert(0, "50000")
    self.entry_kasa.pack(side="left", fill="x", expand=True, padx=(0, 8))

    ctk.CTkButton(
        row_kasa,
        text="USTAW",
        width=85,
        height=34,
        corner_radius=8,
        fg_color="#00c853",
        hover_color="#009624",
        text_color="#0b0c10",
        font=ctk.CTkFont(size=12, weight="bold"),
        command=lambda: self.ustaw_wartosc("kasa", self.entry_kasa.get()),
    ).pack(side="right")

    card_fran = ctk.CTkFrame(
        tab_sklep,
        fg_color="#1a1d26",
        corner_radius=12,
        border_width=1,
        border_color="#2a2f3d",
    )
    card_fran.pack(fill="x", padx=8, pady=6)

    fran_top = ctk.CTkFrame(card_fran, fg_color="transparent")
    fran_top.pack(fill="x", padx=14, pady=(10, 0))
    ctk.CTkLabel(
        fran_top,
        text="PUNKTY FRANCZYZY",
        font=ctk.CTkFont(size=10, weight="bold"),
        text_color="#8b949e",
    ).pack(side="left")

    self.sw_franczyza = ctk.CTkSwitch(
        fran_top,
        text="Zamroź",
        font=ctk.CTkFont(size=11, weight="bold"),
        progress_color="#00b0ff",
        button_color="#ffffff",
        command=lambda: self.przelacz_zamrozenie(
            "franczyza", self.sw_franczyza
        ),
    )
    self.sw_franczyza.pack(side="right")

    self.lbl_franczyza = ctk.CTkLabel(
        card_fran,
        text="--- pkt",
        font=ctk.CTkFont(family="Segoe UI", size=26, weight="bold"),
        text_color="#00b0ff",
    )
    self.lbl_franczyza.pack(anchor="w", padx=14, pady=(0, 8))

    row_fran = ctk.CTkFrame(card_fran, fg_color="transparent")
    row_fran.pack(fill="x", padx=14, pady=(0, 12))
    self.entry_franczyza = ctk.CTkEntry(
        row_fran,
        placeholder_text="Liczba punktów...",
        height=34,
        corner_radius=8,
        fg_color="#12141a",
        border_color="#2a2f3d",
    )
    self.entry_franczyza.insert(0, "100")
    self.entry_franczyza.pack(side="left", fill="x", expand=True, padx=(0, 8))

    ctk.CTkButton(
        row_fran,
        text="USTAW",
        width=85,
        height=34,
        corner_radius=8,
        fg_color="#00b0ff",
        hover_color="#0081cb",
        text_color="#0b0c10",
        font=ctk.CTkFont(size=12, weight="bold"),
        command=lambda: self.ustaw_wartosc(
            "franczyza", self.entry_franczyza.get()
        ),
    ).pack(side="right")
    # ================= ZAKŁADKA 2: ZEGAR DNIA (TIMER + TEMPO) =================
    card_czas = ctk.CTkFrame(
        tab_czas,
        fg_color="#1a1d26",
        corner_radius=12,
        border_width=1,
        border_color="#2a2f3d",
    )
    card_czas.pack(fill="x", padx=8, pady=8)

    czas_top = ctk.CTkFrame(card_czas, fg_color="transparent")
    czas_top.pack(fill="x", padx=14, pady=(10, 0))
    ctk.CTkLabel(
        czas_top,
        text="AKTUALNA GODZINA W SKLEPIE",
        font=ctk.CTkFont(size=10, weight="bold"),
        text_color="#8b949e",
    ).pack(side="left")

    self.sw_timer = ctk.CTkSwitch(
        czas_top,
        text="Zatrzymaj czas",
        font=ctk.CTkFont(size=11, weight="bold"),
        progress_color="#ffab40",
        button_color="#ffffff",
        command=lambda: self.przelacz_zamrozenie("timer", self.sw_timer),
    )
    self.sw_timer.pack(side="right")

    self.lbl_timer = ctk.CTkLabel(
        card_czas,
        text="--:--",
        font=ctk.CTkFont(family="Segoe UI", size=32, weight="bold"),
        text_color="#ffab40",
    )
    self.lbl_timer.pack(pady=(2, 8))

    presets_czas = ctk.CTkFrame(card_czas, fg_color="transparent")
    presets_czas.pack(fill="x", padx=14, pady=(0, 8))
    for godz, tekst in [
        (8.0, "08:00 Rano"),
        (14.0, "14:00 Południe"),
        (20.0, "20:00 Wieczór"),
    ]:
      ctk.CTkButton(
          presets_czas,
          text=tekst,
          height=28,
          corner_radius=6,
          fg_color="#232834",
          hover_color="#ff9100",
          font=ctk.CTkFont(size=11, weight="bold"),
          command=lambda g=godz: self.ustaw_wartosc("timer", str(g)),
      ).pack(side="left", fill="x", expand=True, padx=2)

    row_time = ctk.CTkFrame(card_czas, fg_color="transparent")
    row_time.pack(fill="x", padx=14, pady=(0, 12))
    self.entry_timer = ctk.CTkEntry(
        row_time,
        placeholder_text="Np. 10.5 = 10:30",
        height=32,
        corner_radius=8,
        fg_color="#12141a",
        border_color="#2a2f3d",
    )
    self.entry_timer.insert(0, "10.0")
    self.entry_timer.pack(side="left", fill="x", expand=True, padx=(0, 8))

    ctk.CTkButton(
        row_time,
        text="USTAW",
        width=85,
        height=32,
        corner_radius=8,
        fg_color="#ffab40",
        hover_color="#ff9100",
        text_color="#0b0c10",
        font=ctk.CTkFont(size=12, weight="bold"),
        command=lambda: self.ustaw_wartosc("timer", self.entry_timer.get()),
    ).pack(side="right")

    # Karta Tempa Dnia (Wolniej / Szybciej)
    card_tempo = ctk.CTkFrame(
        tab_czas,
        fg_color="#1a1d26",
        corner_radius=12,
        border_width=1,
        border_color="#2a2f3d",
    )
    card_tempo.pack(fill="x", padx=8, pady=6)

    ctk.CTkLabel(
        card_tempo,
        text="TEMPO UPŁYWU DNIA (Dłuższy lub krótszy dzień)",
        font=ctk.CTkFont(size=10, weight="bold"),
        text_color="#8b949e",
    ).pack(anchor="w", padx=14, pady=(10, 2))

    self.lbl_tempo_info = ctk.CTkLabel(
        card_tempo,
        text="Aktualne tempo: 1.00x (Normalnie)",
        font=ctk.CTkFont(size=12, weight="bold"),
        text_color="#ffffff",
    )
    self.lbl_tempo_info.pack(anchor="w", padx=14, pady=(0, 6))

    self.slider_tempo = ctk.CTkSlider(
        card_tempo,
        from_=0.1,
        to=5.0,
        number_of_steps=49,
        progress_color="#ffab40",
        button_color="#ffffff",
        command=self.zmien_tempo_czasu,
    )
    self.slider_tempo.set(1.0)
    self.slider_tempo.pack(fill="x", padx=14, pady=(0, 8))

    quick_tempo = ctk.CTkFrame(card_tempo, fg_color="transparent")
    quick_tempo.pack(fill="x", padx=14, pady=(0, 12))
    for mnoznik, opis in [
        (0.25, "0.25x (4x dłużej)"),
        (0.5, "0.5x (2x dłużej)"),
        (1.0, "1.0x (Norma)"),
        (3.0, "3.0x (Szybciej)"),
    ]:
      ctk.CTkButton(
          quick_tempo,
          text=opis,
          height=26,
          corner_radius=6,
          fg_color="#232834",
          hover_color="#ff9100",
          font=ctk.CTkFont(size=10, weight="bold"),
          command=lambda m=mnoznik: self.ustaw_preset_tempa(m),
      ).pack(side="left", fill="x", expand=True, padx=2)

    # ================= ZAKŁADKA 3: BINDY & POMOC =================
    card_bindy = ctk.CTkFrame(
        tab_bindy,
        fg_color="#1a1d26",
        corner_radius=12,
        border_width=1,
        border_color="#2a2f3d",
    )
    card_bindy.pack(fill="x", padx=8, pady=(10, 8))

    ctk.CTkLabel(
        card_bindy,
        text="SKRÓTY KLAWISZOWE (Kliknij, aby ustawić / ESC czyści)",
        font=ctk.CTkFont(size=10, weight="bold"),
        text_color="#8b949e",
    ).pack(anchor="w", padx=14, pady=(10, 8))

    self.btn_b1 = self.dodaj_wiersz_binda(
        card_bindy, "Dodaj +10 000 $:", self.bind_dodaj_kase, "dodaj_kase"
    )
    self.btn_b2 = self.dodaj_wiersz_binda(
        card_bindy, "Zamroź / Odmroź kasę:", self.bind_zamroz_kase, "zamroz_kase"
    )
    self.btn_b3 = self.dodaj_wiersz_binda(
        card_bindy, "Zatrzymaj / Wznów czas:", self.bind_zamroz_czas, "zamroz_czas"
    )
    card_info = ctk.CTkFrame(
        tab_bindy,
        fg_color="#1a1d26",
        corner_radius=12,
        border_width=1,
        border_color="#2a2f3d",
    )
    card_info.pack(fill="x", padx=8, pady=6)

    ctk.CTkLabel(
        card_info,
        text="WAŻNE WSKAZÓWKI:",
        font=ctk.CTkFont(size=10, weight="bold"),
        text_color="#00e676",
    ).pack(anchor="w", padx=14, pady=(10, 4))

    info_tekst = (
        "• Działa tylko u HOSTA sesji (osoby zakładającej sklep).\n"
        "• Licznik w rogu ekranu gry odświeży się po pierwszym\n"
        "  zakupie, kasowaniu lub postawieniu przedmiotu.\n"
        "• Dźwięk potwierdza, że skrót zadziałał poprawnie."
    )
    ctk.CTkLabel(
        card_info,
        text=info_tekst,
        font=ctk.CTkFont(size=11),
        text_color="#c9d1d9",
        justify="left",
    ).pack(anchor="w", padx=14, pady=(0, 12))

    ctk.CTkLabel(
        self.frame_main,
        text="ℹ  Pamiętaj: licznik w grze odświeży się przy pierwszej transakcji.",
        font=ctk.CTkFont(size=11),
        text_color="#8b949e",
    ).pack(pady=(0, 12))

  def dodaj_wiersz_binda(self, rodzic, tekst, klawisz, akcja):
    row = ctk.CTkFrame(rodzic, fg_color="transparent")
    row.pack(fill="x", padx=14, pady=5)
    ctk.CTkLabel(
        row, text=tekst, font=ctk.CTkFont(size=12), text_color="#e6edf3"
    ).pack(side="left")

    napis = klawisz.upper() if klawisz else "BRAK"
    btn = ctk.CTkButton(
        row,
        text=napis,
        width=85,
        height=28,
        corner_radius=6,
        fg_color="#232834",
        hover_color="#323949",
        border_width=1,
        border_color="#384052",
        font=ctk.CTkFont(size=11, weight="bold"),
        command=lambda: self.rozpocznij_zmiane_binda(akcja),
    )
    btn.pack(side="right")
    return btn

  def rozpocznij_zmiane_binda(self, akcja):
    if self.nasluchiwanie_binda:
      return
    self.nasluchiwanie_binda = akcja
    mapa = {
        "dodaj_kase": self.btn_b1,
        "zamroz_kase": self.btn_b2,
        "zamroz_czas": self.btn_b3,
    }
    mapa[akcja].configure(text="WCIŚNIJ...", fg_color="#ff5252")
    threading.Thread(
        target=self.czekaj_na_klawisz, args=(akcja, mapa[akcja]), daemon=True
    ).start()

  def czekaj_na_klawisz(self, akcja, przycisk):
    time.sleep(0.15)
    nowy = keyboard.read_key()

    if nowy.lower() == "esc":
      nowy = None

    if akcja == "dodaj_kase":
      self.bind_dodaj_kase = nowy
    elif akcja == "zamroz_kase":
      self.bind_zamroz_kase = nowy
    elif akcja == "zamroz_czas":
      self.bind_zamroz_czas = nowy

    napis = nowy.upper() if nowy else "BRAK"
    przycisk.configure(text=napis, fg_color="#232834")
    self.odswiez_bindy()
    self.nasluchiwanie_binda = None
    self.zagraj_efekt("bind")

  def odswiez_bindy(self):
    try:
      keyboard.unhook_all_hotkeys()
    except Exception:
      pass

    if self.bind_dodaj_kase:
      keyboard.add_hotkey(self.bind_dodaj_kase, self.hotkey_dodaj_kase)
    if self.bind_zamroz_kase:
      keyboard.add_hotkey(
          self.bind_zamroz_kase,
          lambda: self.hotkey_przelacz("kasa", self.sw_kasa),
      )
    if self.bind_zamroz_czas:
      keyboard.add_hotkey(
          self.bind_zamroz_czas,
          lambda: self.hotkey_przelacz("timer", self.sw_timer),
      )

  # --- SYSTEM AUTOMATYCZNYCH AKTUALIZACJI (GITHUB) ---
  def sprawdz_aktualizacje(self):
    try:
      req = urllib.request.Request(
          URL_VERSION_JSON, headers={"User-Agent": "Mozilla/5.0"}
      )
      with urllib.request.urlopen(req, timeout=5) as resp:
        dane = json.loads(resp.read().decode("utf-8"))
        zdalna_wersja = str(dane.get("version", "")).strip()
        if zdalna_wersja and zdalna_wersja != AKTUALNA_WERSJA:
          self.nowa_wersja_dostepna = zdalna_wersja
          self.url_nowego_exe = dane.get("url")
          self.opis_aktualizacji = dane.get("opis", "")
    except Exception:
      pass

  def rozpocznij_aktualizacje(self):
    if self.pobieranie_w_toku or not self.url_nowego_exe:
      return
    self.pobieranie_w_toku = True
    self.btn_update_load.configure(
        text="⏳ POBIERANIE AKTUALIZACJI...", state="disabled"
    )
    self.btn_update_main.configure(
        text="⏳ POBIERANIE...", state="disabled"
    )
    threading.Thread(target=self.pobierz_i_podmien_exe, daemon=True).start()

  def pobierz_i_podmien_exe(self):
    try:
      if not getattr(sys, "frozen", False):
        self.btn_update_main.configure(text="TYLKO W .EXE")
        self.btn_update_load.configure(text="Aktualizacja działa w pliku .exe")
        self.pobieranie_w_toku = False
        return

      aktualny_exe = sys.executable
      folder = os.path.dirname(aktualny_exe)
      nowy_exe = os.path.join(folder, "SupermarketTrainer_new.exe")
      skrypt_bat = os.path.join(folder, "update_trainer.bat")

      req = urllib.request.Request(
          self.url_nowego_exe, headers={"User-Agent": "Mozilla/5.0"}
      )
      with urllib.request.urlopen(req, timeout=30) as resp:
        with open(nowy_exe, "wb") as f:
          f.write(resp.read())

      bat_tresc = f"""@echo off
timeout /t 2 /nobreak >nul
del "{aktualny_exe}"
move "{nowy_exe}" "{aktualny_exe}"
start "" "{aktualny_exe}"
del "%~f0"
"""
      with open(skrypt_bat, "w", encoding="utf-8") as f:
        f.write(bat_tresc)

      self.zagraj_efekt("wlacz")
      time.sleep(0.3)
      subprocess.Popen(
          skrypt_bat,
          shell=True,
          creationflags=subprocess.CREATE_NO_WINDOW,
      )
      os._exit(0)
    except Exception:
      self.pobieranie_w_toku = False
      self.btn_update_load.configure(
          text="❌ BŁĄD POBIERANIA — SPRÓBUJ PONOWNIE", state="normal"
      )
      self.btn_update_main.configure(text="❌ BŁĄD", state="normal")

  def generuj_dzwiek_wav(self, nuty):
    probkowanie = 44100
    bufor = io.BytesIO()
    with wave.open(bufor, "wb") as plik_wav:
      plik_wav.setnchannels(1)
      plik_wav.setsampwidth(2)
      plik_wav.setframerate(probkowanie)

      dane = bytearray()
      for czestotliwosc, czas_s in nuty:
        liczba_probek = int(probkowanie * czas_s)
        for i in range(liczba_probek):
          obwiednia = math.sin(math.pi * (i / liczba_probek))
          probka = int(
              12000
              * obwiednia
              * math.sin(2 * math.pi * czestotliwosc * (i / probkowanie))
          )
          dane.extend(struct.pack("<h", probka))
      plik_wav.writeframes(dane)
    return bufor.getvalue()

  def zagraj_efekt(self, typ="sukces"):
    melodie = {
        "sukces": [(587, 0.07), (880, 0.11)],
        "wlacz": [(523, 0.06), (659, 0.06), (784, 0.10)],
        "wylacz": [(784, 0.06), (523, 0.10)],
        "bind": [(1046, 0.08)],
    }
    nuty = melodie.get(typ, melodie["sukces"])
    wav_bytes = self.generuj_dzwiek_wav(nuty)
    threading.Thread(
        target=lambda: winsound.PlaySound(
            wav_bytes, winsound.SND_MEMORY | winsound.SND_NODEFAULT
        ),
        daemon=True,
    ).start()
  def znajdz_baze_gamedata(self):
    try:
      adres = self.pm.read_longlong(self.adres_startowy)
      for offset in BAZOWE_OFFSETY:
        adres = self.pm.read_longlong(adres + offset)
      kasa = self.pm.read_float(adres + 0x508)
      zegar = self.pm.read_float(adres + 0x51C)
      if not math.isnan(kasa) and 0.0 <= zegar <= 24.5:
        return adres
    except Exception:
      pass

    try:
      class MEMORY_BASIC_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BaseAddress", ctypes.c_void_p),
            ("AllocationBase", ctypes.c_void_p),
            ("AllocationProtect", ctypes.c_ulong),
            ("PartitionId", ctypes.c_ushort),
            ("RegionSize", ctypes.c_size_t),
            ("State", ctypes.c_ulong),
            ("Protect", ctypes.c_ulong),
            ("Type", ctypes.c_ulong),
        ]

      mbi = MEMORY_BASIC_INFORMATION()
      adres_aktualny = 0x10000000000
      adres_koncowy = 0x35000000000

      while adres_aktualny < adres_koncowy:
        res = ctypes.windll.kernel32.VirtualQueryEx(
            self.pm.process_handle,
            ctypes.c_void_p(adres_aktualny),
            ctypes.byref(mbi),
            ctypes.sizeof(mbi),
        )
        if not res:
          break

        if (
            mbi.State == 0x1000
            and mbi.Protect == 0x04
            and 0x10000 <= mbi.RegionSize <= 0x2000000
        ):
          try:
            bufor = self.pm.read_bytes(mbi.BaseAddress, mbi.RegionSize)
            for off in range(0, len(bufor) - 0x220, 8):
              ptr_vtable, ptr_monitor = struct.unpack_from("<QQ", bufor, off)
              if not (
                  0x10000000000 <= ptr_vtable <= 0x7FFFFFFFFFFF
                  and (
                      ptr_monitor == 0
                      or 0x10000000000 <= ptr_monitor <= 0x7FFFFFFFFFFF
                  )
              ):
                continue

              kasa, exp, pkt, dzien, _, zegar = struct.unpack_from(
                  "<fiiiif", bufor, off + 0x1E8
              )
              if (
                  1.0 <= kasa <= 500000000.0
                  and not math.isnan(kasa)
                  and 0 <= exp <= 1000000
                  and 0 <= pkt <= 50000
                  and 1 <= dzien <= 5000
                  and 7.0 <= zegar <= 23.0
                  and not math.isnan(zegar)
              ):
                return (mbi.BaseAddress + off) - 0x320
          except Exception:
            pass

        adres_aktualny += mbi.RegionSize
    except Exception:
      pass

    return None

  def czytaj(self, klucz):
    adres = self.adres_bazy_gamedata + POINTERY[klucz]["ostatni_offset"]
    return (
        self.pm.read_float(adres)
        if POINTERY[klucz]["typ"] == "float"
        else self.pm.read_int(adres)
    )

  def zapisz(self, klucz, wartosc):
    adres = self.adres_bazy_gamedata + POINTERY[klucz]["ostatni_offset"]
    if POINTERY[klucz]["typ"] == "float":
      self.pm.write_float(adres, float(wartosc))
    else:
      self.pm.write_int(adres, int(wartosc))

  def ustaw_wartosc(self, klucz, tekst_wartosci):
    if not self.w_pelni_polaczono:
      return
    try:
      val = (
          float(tekst_wartosci.replace(",", "."))
          if POINTERY[klucz]["typ"] == "float"
          else int(tekst_wartosci)
      )
      self.zapisz(klucz, val)
      if klucz == "timer":
        self.ostatni_odczyt_timera = val
      if self.zamrozenia[klucz]["aktywne"]:
        self.zamrozenia[klucz]["wartosc"] = val
      self.zagraj_efekt("sukces")
    except Exception:
      pass

  def dodaj_wartosc(self, klucz, ile):
    if not self.w_pelni_polaczono:
      return
    try:
      nowa = self.czytaj(klucz) + ile
      self.zapisz(klucz, nowa)
      if self.zamrozenia[klucz]["aktywne"]:
        self.zamrozenia[klucz]["wartosc"] = nowa
      self.zagraj_efekt("sukces")
    except Exception:
      pass

  def przelacz_zamrozenie(self, klucz, switch):
    if not self.w_pelni_polaczono:
      switch.deselect()
      return
    if switch.get() == 1:
      try:
        self.zamrozenia[klucz]["wartosc"] = self.czytaj(klucz)
        self.zamrozenia[klucz]["aktywne"] = True
        self.zagraj_efekt("wlacz")
      except Exception:
        switch.deselect()
    else:
      self.zamrozenia[klucz]["aktywne"] = False
      self.zagraj_efekt("wylacz")

  def zmien_tempo_czasu(self, wartosc):
    self.tempo_czasu = round(float(wartosc), 2)
    if self.tempo_czasu < 1.0:
      opis = f"{self.tempo_czasu:.2f}x (Dzień trwa dłużej)"
    elif self.tempo_czasu > 1.0:
      opis = f"{self.tempo_czasu:.2f}x (Dzień mija szybciej)"
    else:
      opis = "1.00x (Normalnie)"
    self.lbl_tempo_info.configure(text=f"Aktualne tempo: {opis}")

  def ustaw_preset_tempa(self, mnoznik):
    self.slider_tempo.set(mnoznik)
    self.zmien_tempo_czasu(mnoznik)
    self.zagraj_efekt("sukces")

  def hotkey_dodaj_kase(self):
    if not self.w_pelni_polaczono or self.nasluchiwanie_binda:
      return
    self.dodaj_wartosc("kasa", 10000.0)

  def hotkey_przelacz(self, klucz, switch):
    if not self.w_pelni_polaczono or self.nasluchiwanie_binda:
      return
    if switch.get() == 1:
      switch.deselect()
    else:
      switch.select()
    self.przelacz_zamrozenie(klucz, switch)

  def odswiez_ekran(self):
    if self.nowa_wersja_dostepna and not self.pobieranie_w_toku:
      if not self.btn_update_load.winfo_ismapped():
        self.btn_update_load.configure(
            text=f"⬇ AKTUALIZUJ DO v{self.nowa_wersja_dostepna}"
        )
        self.btn_update_load.pack(pady=(0, 20), padx=20, fill="x")
      if not self.btn_update_main.winfo_ismapped():
        self.btn_update_main.configure(
            text=f"⬇ v{self.nowa_wersja_dostepna}"
        )
        self.btn_update_main.pack(side="right", padx=(0, 8))

    if self.w_pelni_polaczono:
      if not self.frame_main.winfo_ismapped():
        self.pokaz_glowne_menu()
      self.lbl_kasa.configure(text=self.stan_kasa_tekst)
      self.lbl_franczyza.configure(text=self.stan_fran_tekst)
      self.lbl_timer.configure(text=self.stan_timer_tekst)
    else:
      if not self.frame_loading.winfo_ismapped():
        self.pokaz_ekran_ladowania()
      self.sw_kasa.deselect()
      self.sw_franczyza.deselect()
      self.sw_timer.deselect()

    self.after(200, self.odswiez_ekran)

  def petla_w_tle(self):
    while True:
      try:
        if self.pm is None:
          self.stan_etap_tekst = "Oczekiwanie na uruchomienie gry..."
          self.stan_etap_podtytul = "Uruchom Supermarket Together na Steam"
          self.pm = pymem.Pymem(NAZWA_PROCESU)
          mod = pymem.process.module_from_name(
              self.pm.process_handle, MODUL_BAZOWY
          )
          self.adres_startowy = mod.lpBaseOfDll + ADRES_BAZOWY

        if self.adres_bazy_gamedata is None:
          self.stan_etap_tekst = "Skanowanie pamięci sklepu (GameData)..."
          self.stan_etap_podtytul = (
              "Gra wykryta! Załóż serwer lub wczytaj zapis jako Host"
          )
          znaleziony = self.znajdz_baze_gamedata()
          if znaleziony:
            self.adres_bazy_gamedata = znaleziony
            self.ostatni_odczyt_timera = None
            self.w_pelni_polaczono = True
            self.zagraj_efekt("wlacz")
          else:
            time.sleep(0.5)
            continue

        val_kasa = self.czytaj("kasa")
        val_fran = self.czytaj("franczyza")
        val_timer = self.czytaj("timer")

        if not (0.0 <= val_timer <= 24.5 and 0 <= val_fran <= 100000):
          self.adres_bazy_gamedata = None
          self.w_pelni_polaczono = False
          continue

        if self.zamrozenia["kasa"]["aktywne"]:
          self.zapisz("kasa", self.zamrozenia["kasa"]["wartosc"])
          val_kasa = self.zamrozenia["kasa"]["wartosc"]
        self.stan_kasa_tekst = f"{val_kasa:,.2f} $".replace(",", " ")

        if self.zamrozenia["franczyza"]["aktywne"]:
          self.zapisz("franczyza", self.zamrozenia["franczyza"]["wartosc"])
          val_fran = self.zamrozenia["franczyza"]["wartosc"]
        self.stan_fran_tekst = f"{val_fran} pkt"

        if self.zamrozenia["timer"]["aktywne"]:
          self.zapisz("timer", self.zamrozenia["timer"]["wartosc"])
          val_timer = self.zamrozenia["timer"]["wartosc"]
          self.ostatni_odczyt_timera = val_timer
        else:
          if (
              self.ostatni_odczyt_timera is not None
              and self.tempo_czasu != 1.0
          ):
            roznica = val_timer - self.ostatni_odczyt_timera
            if 0.0 < roznica < 0.5:
              nowy_czas = self.ostatni_odczyt_timera + (
                  roznica * self.tempo_czasu
              )
              self.zapisz("timer", nowy_czas)
              val_timer = nowy_czas
          self.ostatni_odczyt_timera = val_timer

        self.stan_timer_tekst = (
            f"{int(val_timer):02d}:{int((val_timer % 1) * 60):02d}"
        )

      except Exception:
        self.pm = None
        self.adres_bazy_gamedata = None
        self.ostatni_odczyt_timera = None
        self.w_pelni_polaczono = False
        for k in self.zamrozenia:
          self.zamrozenia[k]["aktywne"] = False
        self.stan_etap_tekst = "Oczekiwanie na uruchomienie gry..."
        self.stan_etap_podtytul = "Uruchom Supermarket Together na Steam"

      time.sleep(0.15)

if __name__ == "__main__":
  app = ProTrainer()
  app.mainloop()
