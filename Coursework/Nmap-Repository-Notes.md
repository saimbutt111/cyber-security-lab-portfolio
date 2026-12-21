# Nmap Repository Research Notes

## Course
ICT - Introduction to Git and GitHub

## Purpose
These notes document the process of researching and inspecting
the official Nmap source-code repository.

## Repository
https://github.com/nmap/nmap

## Commands Used

### 1. Clone the repository
git clone https://github.com/nmap/nmap.git

Downloads a local copy of the Nmap repository.

### 2. Enter the repository
cd nmap

Moves into the cloned repository directory.

### 3. Read the README
cat README.md | head -n 40

Displays the first 40 lines of the README file.

### 4. View recent commits
git log --oneline -10

Displays the ten most recent commits in a compact format.

## Learning Outcome
This exercise helped me understand how to inspect an
open-source security tool, review its documentation,
and examine its development history using Git.
