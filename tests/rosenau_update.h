// rosenau_update.h - lets a game say "a newer build is out", update itself and come back.  C++11, no other files needed.
//
//   #include "rosenau_update.h"
//   rosenau_update::look("plunderbay");              // once at start, with the game's id on the shelf; returns at once, works in the background
//   if (rosenau_update::ready()) ...                 // title screen: "BUILD 29 IS OUT   Y  UPDATE", from version() and notes()
//   if (pressed) { save(); SDL_Quit(); rosenau_update::go(); return 0; }
//
// go() closes nothing itself: save and shut the window and sound first, then leave the program.  The Rosenau Productions Updater comes up, installs
// this one game with a progress bar and starts it again.  Only show the offer on the title screen, never in the middle of a game.
// Nothing happens (ready() stays false) when the Updater is not installed, is older than 1.2, has no key, or there is no internet.
#pragma once
#include <atomic>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <thread>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#else
#include <fcntl.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
extern char** environ;
#ifndef ROSENAU_UPDATE_DATA
#define ROSENAU_UPDATE_DATA "/userdata"      // Batocera's data disk; only the test sets another one
#endif
#endif

namespace rosenau_update {
namespace detail {
struct State { std::atomic<bool> ready{false}; std::string id, version, notes; long long bytes = 0; };
inline State& st() { static State* s = new State; return *s; }      // never destroyed: the background thread may outlive main()

#ifdef _WIN32
inline std::wstring wide(const std::string& s) {
  int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), 0, 0); std::wstring w(n, 0);
  MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), &w[0], n); return w;
}
inline std::wstring home() { wchar_t b[32768]; DWORD n = GetEnvironmentVariableW(L"LOCALAPPDATA", b, 32768); return n && n < 32768 ? std::wstring(b, n) + L"\\RosenauProductions\\Updater" : L""; }
inline std::string slurp(const std::string& rel) {
  std::wstring p = home(); if (p.empty()) return "";
  p += L"\\" + wide(rel); for (auto& c : p) if (c == L'/') c = L'\\';
  FILE* f = _wfopen(p.c_str(), L"rb"); if (!f) return "";
  std::string s; char b[4096]; size_t n; while ((n = fread(b, 1, sizeof b, f)) > 0) s.append(b, n); fclose(f); return s;
}
#else
inline std::string home() {
#ifdef __APPLE__
  const char* h = getenv("HOME"); return h ? std::string(h) + "/Library/Application Support/Rosenau Productions/Updater" : "";
#else
  return ROSENAU_UPDATE_DATA "/system/rosenau-updater";
#endif
}
inline std::string slurp(const std::string& rel) {
  FILE* f = fopen((home() + "/" + rel).c_str(), "rb"); if (!f) return "";
  std::string s; char b[4096]; size_t n; while ((n = fread(b, 1, sizeof b, f)) > 0) s.append(b, n); fclose(f); return s;
}
#endif
inline std::string line(const std::string& s, int n) {
  size_t a = 0; while (n--) { a = s.find('\n', a); if (a == std::string::npos) return ""; a++; }
  std::string r = s.substr(a, s.find('\n', a) - a); if (!r.empty() && r.back() == '\r') r.pop_back(); return r;
}
// the Python and the folder of the Updater; false when there is none that can do this
inline bool tool(std::string& py, std::string& dir) {
#if defined(_WIN32) || defined(__APPLE__)
  std::string s = slurp("command.txt"); py = line(s, 0); dir = line(s, 1); return !py.empty() && !dir.empty();
#else
  py = "/usr/bin/python3"; dir = ROSENAU_UPDATE_DATA "/roms/ports/rosenauupdater"; return access((dir + "/check.py").c_str(), R_OK) == 0;
#endif
}
// starts "py -B dir/script args"; wait: until it is done
inline bool start(const std::string& py, const std::string& dir, const char* script, const std::string& a1, const std::string& a2, const std::string& a3, const std::string& a4, bool wait) {
#ifdef _WIN32
  std::string c = "\"" + py + "\" -B \"" + dir + "\\" + script + "\""; for (auto* a : {&a1, &a2, &a3, &a4}) if (!a->empty()) c += " " + *a;
  std::wstring w = wide(c); STARTUPINFOW si{}; si.cb = sizeof si; PROCESS_INFORMATION p{};
  if (!CreateProcessW(0, &w[0], 0, 0, FALSE, CREATE_NO_WINDOW, 0, 0, &si, &p)) return false;
  if (wait) WaitForSingleObject(p.hProcess, 120000);
  CloseHandle(p.hThread); CloseHandle(p.hProcess); return true;
#else
  std::string f = dir + "/" + script; const char* v[8] = {py.c_str(), "-B", f.c_str()}; int n = 3; for (auto* a : {&a1, &a2, &a3, &a4}) if (!a->empty()) v[n++] = a->c_str();
  pid_t pid; if (posix_spawn(&pid, py.c_str(), 0, 0, (char* const*)v, environ)) return false;
  int s; if (wait) waitpid(pid, &s, 0);
  return true;
#endif
}
}  // namespace detail

inline void look(const char* id) {
  using namespace detail; State& s = st(); if (!s.id.empty()) return;
  for (const char* c = id; *c; c++) if (!isalnum((unsigned char)*c)) return;
  s.id = id;
  std::thread([] {
    State& s = st(); std::string py, dir; if (!tool(py, dir) || !start(py, dir, "check.py", s.id, "", "", "", true)) return;
    std::string t = slurp("check/" + s.id + ".txt"); if (line(t, 0).empty()) return;
    s.version = line(t, 0); s.bytes = atoll(line(t, 1).c_str()); s.notes = line(t, 2); s.ready = true;
  }).detach();
}
inline bool ready() { return detail::st().ready; }
inline std::string version() { return ready() ? detail::st().version : ""; }      // "Build 29"
inline std::string notes() { return ready() ? detail::st().notes : ""; }          // what is new, one line, can be long
inline int megabytes() { return ready() ? (int)((detail::st().bytes + 1048575) >> 20) : 0; }

// Batocera: becomes the Updater and does not return.  Windows, Mac: starts it; leave the program right after.  False: could not be started, go on.
inline bool go() {
  using namespace detail; std::string py, dir; if (!ready() || !tool(py, dir)) return false;
#ifdef _WIN32
  return start(py, dir, "main.py", "--update", st().id, "--wait", std::to_string(GetCurrentProcessId()), false);
#elif defined(__APPLE__)
  return start(py, dir, "main.py", "--update", st().id, "--wait", std::to_string(getpid()), false);
#else
  for (int f = 3; f < 1024; f++) { int k = fcntl(f, F_GETFD); if (k >= 0) fcntl(f, F_SETFD, k | FD_CLOEXEC); }      // let go of screen, sound and pads
  execl("/bin/bash", "bash", (dir.substr(0, dir.rfind('/')) + "/RosenauUpdater.sh").c_str(), "--update", st().id.c_str(), (char*)0);
  return false;
#endif
}
}  // namespace rosenau_update
