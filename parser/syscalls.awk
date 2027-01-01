# Produce the same vocabulary for both directions. No runtime file lookup.
BEGIN { FS = "\t" }
/^#/ { next }
NF != 3 || $1 !~ /^(0|[1-9][0-9]*)$/ || $1 > 255 || seen[$1]++ { bad = 1; exit 1 }
{
    for (i = 2; i <= 3; i++) {
        if ($i == "-") continue
        if ($i !~ /^[a-z][a-z_0-9]*$/ || $i ~ /^sys[0-9]+$/ || used[i,$i]++) { bad = 1; exit 1 }
        rows[i] = rows[i] sprintf("        %d => \"%s\",\n", 31 + $1, $i)
    }
}
END {
    if (bad) { print "invalid syscall row " NR > "/dev/stderr"; exit 1 }
    print "fn listing_name(op: i64, probe: bool) -> str {"
    print "    if probe { return match op {"
    printf "%s", rows[3]
    print "        _ => op_name(op),\n    } }"
    print "    match op {"
    printf "%s", rows[2]
    print "        _ => op_name(op),\n    }\n}"
}
