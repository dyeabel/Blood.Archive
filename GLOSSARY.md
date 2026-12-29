# Glossary

## Archive in parts
One archive cut into several files, `name.zip.001`, `name.zip.002` and so on. All parts together are the archive: it is replaced, moved and deleted as a whole.
_Avoid:_ volume, multi-volume archive
_See also:_ Part

## Part
One file of an archive in parts. It is of no use alone.

## Self-extracting program
An `.exe` with a program in front and an archive behind it, which unpacks itself when it is started. It can be opened and extracted, but not changed.
_Avoid:_ SFX, stub

## Version of an entry
One of several entries with exactly the same name in one archive, as `tar -r` makes them. The last one counts.
_See also:_ Clashing names

## Clashing names
Entries whose names differ only in small and capital letters. They are different files, which Windows cannot keep side by side.
_Avoid:_ duplicate
_See also:_ Version of an entry
