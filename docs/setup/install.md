# Setup

### Requirements

- Python 3.12+
- treelib 1.7.1+
- blessed 1.20.0 (or up to 1.30.0)

!!! note "treelib Version"
    Do not use treelib 1.7.0 or you will encounter errors when trees are displayed.

!!! note "blessed Version"
    Do not use version of blessed after 1.30.0 since XTGETTCAP queries were introduced which lead to terminal leaks. If one must use a new version then should set the environment variable TERM_PROGRAM to Apple_Terminal.

### Installation

```
$ python3 --version  # 3.12+
$ python3 -m venv .venv
$ source .venv/bin/activate
(.venv) $ pip3 install treelib==1.8.0 blessed==1.20.0
(.venv) $ git clone https://github.com/PrincetonUniversity/myshare
(.venv) $ python3 myshare.py
```

Other projects
       https://github.com/molgenis/cluster-utils
       https://altlinux.pkgs.org/p11/autoimports-noarch/perl-Slurm-Sshare-1.2.2-alt1.noarch.rpm.html#google_vignette
       https://hpc-docs.uni.lu/slurm/fairsharing/

       Box-drawing characters are used in the output.

Leading spaces in each line of the output of sshare are used to determine
   the level of the tree.

   Note that andlinger has users at level 5 in the tree.

   from sharetree import ShareTree
   mytree = ShareTree(); mytree.get_raw_data(); mytree.parse()
