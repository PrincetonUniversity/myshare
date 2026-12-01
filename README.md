# myshare

`myshare` wraps Slurm `sshare` to explain queue times to users in plain language.

## Requirements

- Python 3.12+
- treelib 1.7.1+
- blessed 1.20.0 (or up to 1.30.0)

Note: Do not use treelib 1.7.0 or you will encounter errors when trees are displayed. Do not use versions of blessed beyond 1.30.0 or certain terminals will encounter escape sequence leaks.

## Installation

```
$ python3 --version  # 3.12+
$ python3 -m venv .venv
$ source .venv/bin/activate
(.venv) $ pip3 install treelib==1.8.0 blessed==1.20.0
(.venv) $ git clone https://github.com/PrincetonUniversity/myshare
```

## Usage

```
$ myshare                  # quick explanation of your queue times
$ myshare -u <user>        # same as above but for a specific user
$ myshare -A <account>     # show top users under account
$ myshare -A <account> -g  # same as above but grouped by sub-account
$ myshare -h               # help menu
```
