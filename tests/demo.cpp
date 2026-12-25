// the smallest "game" for game_test.py: waits for the offer and takes it.  Writes what happens to the file named in DEMO_LOG.
#include "rosenau_update.h"
#include <chrono>
#define TEXT2(x) #x
#define TEXT1(x) TEXT2(x)
static void say(const std::string& s) { if (FILE* f = fopen(getenv("DEMO_LOG"), "a")) { fprintf(f, "%s\n", s.c_str()); fclose(f); } }
int main() {
  say(std::string("started ") + TEXT1(VER)); rosenau_update::look("demo");
  for (int i = 0; i < 150 && !rosenau_update::ready(); i++) std::this_thread::sleep_for(std::chrono::milliseconds(100));
  if (!rosenau_update::ready()) { say("nothing new"); return 0; }
  say("offer " + rosenau_update::version() + ", " + std::to_string(rosenau_update::megabytes()) + " MB, " + rosenau_update::notes());
  say(rosenau_update::go() ? "leaving" : "could not start"); return 0;
}
