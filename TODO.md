Any pitfalls for the agent in working between the vm and host, in this session? Whats the fix? Where was it stuck or took the long way? What instructions should zed get in its AGENTS.md so its more streamlined?

Check subagents too.

What commands needed prompting? What patterns should we add to zed?

Should we reduce the declared context size for glm 5.4 in zed, to avoid compaction issues and `prompt exceeds max length`

Selecting username in dropdown type error. Test.

why root is allowed this command?
root@ribbeans:~# ribbeanssuperuserloginlink
No superuser exists. Create one by hand, then run this again:
  cd /srv/ribbeans/main && ./run djangomanage createuser <first> <last> <email> --superuser

Check session logs and see what all commands needed prompts. We should minimise approval prompts.
Allow to delete files in repo.
Consider mounting files in incus vm, editing them and building frontend or restarting django app to get a very fast feedback loop. Try to avoid linters till stuff is working. Then running full lint suite when its ready and moving the updates to host repo. Before running a command on host, try to run it in vm. This will reduce number of approvals user has to do.
Check the session and see how it could have been faster.

Full width content and bigger logo, upload image and see

openai compat provider should specify thinking strength

does script create debian user? Yes, and its a nonstandard user
create ribbeansagent (can sudo) and ribbeansapp
we should `su ribbeansagent` and see the banner
Report disk space and system health
Show banner

Maybe stupid idea:
add ssh key for debian while provisioning
should ban password login?
report if keys are installed on first run

ribbeans org/repo - local push, CI?
Agents can search stuff and generate own provision command from main site
Curl bash link from ribbeans.com?
Desec dns docs
org/reponame with main thing, landing page

Put media and backups elsewhere?

Lets make a chore tracker. We should have chores which have a repetition schedule of either days per week or every N days/weeks/months. It shows chores from earliest to latest due date. Any logged in user can create and complete an instance. Chore titles are clickable links that leads to details page where we can see past instances (who and when completed it) and edit. We can archive chores too and view them with a filter.
Test with changing site theme. Generate color schemes. Then try to upgrade to postgis. And file uploads.
How to document system changes when agent modifies system? Write down scripts?
List backups and time travel
Can agent merge from upstream, minding branch and tags?
Systemd service for backup /srv/
Manually run backup? Add descriptions

Test dbs get backed up
Features - file section with git etc. Readme is crap. Gantt of scout, main work and reviewer prewarm and reviewer action, rework
File shows which commits it was part of and if its part of uncommitted changes
Highlight readme in any dir
Shellcheck and format?
Ty + django
Maki agent with rtk. Keep own extensions
clean the disk after installs?
https://blog.gaborkoos.com/posts/2026-11-12-Your-JS-Error-Is-Lying-to-You/

Admin file uploads - admin can download, both agent and admin can pass files back and forth
UserHistory.record_created(user, user, user.snapshot()) is a mess
Markdown parsing and stuff should return data structures, not just process strings like `assignHeadingIds` in the chain
copy paste detector in main and sub repos

## Upgrades
Bootstrap 6, with dialog element
Vue vapor
Substitute Eslint for Oxlint, Nov 2026
Zig based prettier

## Future
Have a sequence generator for tables
Central tasks - track comments and deadlines
rate limiting for http requests?
Model logs should store FK name, link, url and M2M changes too
Whitelist services for outbound connections
Redis and db memory usage?
Group and mute notification groups
Readonly mode for app?
Mutation tests?
Plantuml
uv and pnpm for cached builds across folders. Dont transfer artifacts from scratch to main.
Telemetry on install
Optimize images for download size
Hanko for login. Smaller Oauth library for each provider.