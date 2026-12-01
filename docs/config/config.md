# Configuration

Edit the file `config.py` for your system.

Number of characters for the output:

```
WIDTH = 80
```

Precision or number of decimal digits for fairshare values:

```
FAIRSHARE_DIGITS = 4
```

# if this path is found for a given node then ignore root
# otherwise level 1 of the tree is considered where slurm does the most important stuff
# this is needed for computing department shares against a total
# if this path is found then ignore root and start at end of path
# is a pattern needed to differentiate different clusters?
# Use --skip=total,pli,ailab to override these config.py settings
# Use --skip="" to not skip any accounts

Accounts that correspond to independent subtrees under the root account:

````
SKIP_ROOT_ACCOUNTS = ("total", "pli", "ailab")
```

URL where users can learn more about job priority and scheduling jobs:

````
MORE_INFO_URL = "https://researchcomputing.princeton.edu/support/knowledge-base/job-priority"
```

(Optional) Tuple of cluster names where the command should not run:

```
IGNORE_CLUSTERS = ("frontier", "elcapitan")
```

Run with `--verbose` to see what cluster name was found.
