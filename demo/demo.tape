# Records demo/demo.gif. Run from the repo root, on a Mac that can reach the speaker:
#   vhs demo/demo.tape
# Needs a configured .env. The wait for the local model is hidden to keep the GIF short.

Output demo/demo.gif
Set Shell zsh
Set FontSize 18
Set Width 1200
Set Height 560
Set Padding 24
Set Theme "Catppuccin Mocha"
Set TypingSpeed 45ms

Hide
Type "source .env && export LOOKBACK_DAYS=3 && clear" Enter
Sleep 1s
Show

Type "newsletter-cast" Sleep 600ms Enter
Wait+Screen@60s /Summarizing/
Sleep 1.5s
Hide
Wait+Screen@300s /Looking for the speaker/
Show
Wait+Screen@120s /Done\./
Sleep 4s
