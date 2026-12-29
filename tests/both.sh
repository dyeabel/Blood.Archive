# Builds both programs and runs the unit tests side by side.
cd "$(dirname "${BASH_SOURCE[0]}")/.." && . ./env.sh
blood test app & a=$!
blood test window & w=$!
blood build arccli.main -o blood-archive.exe & c=$!
bad=0; for p in $a $w $c; do wait $p || bad=1; done
blood build arcwin.main -o blood-archive-desktop.exe || bad=1
exit $bad
