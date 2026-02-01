# The Creation of Melvin's Cafe

![Melvin's Cafe](image.png)

The creation of Melvin's Cafe started as a challenge. But then I just grew whimsical and creative at the end as you can see by the image!

## I just wanna run things!
Alright, here is what I've made in chronological order.

```bash
marimo run src/hc_analysis.py   # this was the first file I made and I used it to explore a couple of things
marimo edit src/hc_analysis.py  # Run it this way if you want to see the code behind it
python subdomain_enum.py        # This is 100% vibe coded. I knew I could get away with it
python src/jobpageref_cli.py    # get the job URLs via the XML feed
python src/jobpage_cli.py       # get the actual vacancies once you've collected the job URLs
                                # as the code is now, this would need to run for a few days in order to
                                # get the full inventory for the biggest sites. I scrape slow per domain on purpose
```

## I'd love to see the data ❤️
I sent a Google Drive link. It's a bit much for a Github repo. But there's also a parquet file in `deliverables`.

## How I approached the problem
I played around a lot with the XML feed. I don't know why but I felt like it had to work, so I was determined on making it work. Eventually If found you could do: `/SearchJobs/"1" OR "2" OR "3" OR "4"/feed/` and it would search for all the IDs. It took me a long time to figure it out and to verify that it worked well enough. I kind of viewed this approach as if one is scanning for "valid addresses" in "memory". Similar techniques happen at the level of hardware analysis.

Then I started enumeration. The enumeration part was fully vibecoded, because all I care about is the output and Claude held its own in this regard. I first started using DNSDumpster and then I just researched ways to improve upon that. At one point I added the Web Archive in there as well. Things I could've added: Github, the XML directories of Avature itself, LinkedIn and probably a lot more.

During this time I was also using Marimo notebooks (similar to Jupyter notebooks) a lot to explore the data a bit, find patterns and all that. Marimo was not fully the right tool for this but it was fun learning about it. Next time I'd use Jupyter notebooks as the reactive model of Marimo got in the way a bit.

Then I started to scrape the job URLs for real for about 123 companies. It took like half a day, while I was coding other stuff.

Once that was done I decided to scrape the vacancies for real. Thanks to refactoring my codebase this part was relatively easy to do. I did not try to solve for the AWS `202`/`challenge.js` challenge because writing a scraper that would appear human-like would put me easily over the time limit.

As seen in the image, I also created a visualization by making a simple react frontend and loading it via Python directly (it's an insanely vibe coded beast, I would not recommend putting this in production, haha). I also didn't consider this to be part of the challenge but I thought it'd be fun to share. It's this HTML file how I'd like to share the data with you, haha. If you want a proper data format (like `.parquet` or anything else) feel free to request it. It also made me curious how I'd like to explore the data. The zaniest feature I've built was to use Zipf's law and use that as tags for the job posts.

## On the use of AI
I use Claude Code extensively, also in my work. I love it. Obviously, I didn't use LLM or LLM-like solution as the end product. Certain things have been vibe coded almost 100%. These things are the enumeration and the React frontend. Could I hand code it? Yes. Did it go faster vibe coding it? Definitely.

The rest has been mostly coded by me. I've used LLMs to scaffold a lot of things and to research things (usually LLMs are faster than searching via Google). But ultimately I couldn't get away with it as the codebase became too unreadable. I've refactored it a lot so that it would make sense.

### Creating new tools for AI (call graphs)
I also vibe coded a project, while I was doing this (I guess I should deduct some hours, haha), that would show a call graph to the LLM so that it would know where it was. I've included the final call graph of this project. It will help quickly discerning the architecture. It's really handy to start an LLM session while giving the current call graph to the LLM.

## Architecture of the codebase
The `src/db` folder shows anything database related. I uses SQLite and polars. These queries first proudly lived scattered throughout my codebase, and that became such a mess that I remembered why MVC is a thing and decided to take the hint and do a similar thing. I recommend starting at `src/client.py`. `src/migrations.py` were all the migrations I needed to perform as this project grew bigger.

The `src/datatypes` shows types and dataclasses that I've used. I didn't use a type or dataclass for everything. But for certain things I noticed it mattered too much compared to leaving it up to chance. The XML parsing is one such example, the code became way more readable by adding types. Also when I added the `JobPageRef` and the `JobPageRef` it became clear to me that this is the perspective I'd like to see my whole project through.

I did not commit `logs` because it's a lot. You can also tell I never looked at them because I never bothered to put it out of the `src` folder, haha. I did commit some `example_logs` so you can see what my output was looking like.

The `src/tests` folder tests the XML parser because I had too many issues with it while refactoring and doing 3 things at once.

The `src/vpn` folder shows all VPN related classes. I almost never used `diagnose_vpn.py`, feel free to remove it. `vpn.py` is a basic VPN client class (hmm... I should've called it `client.py`). `vpn_cooldown.py` tracks the cooldown per vpn config (e.g. should not be used for the last 10 minutes if it already was used, etc.). `vpn_rotator.py` is concerned with rotating the current VPN config or marking the config as bad (if needed). `rotation_coordinator.py` is concerned with synchronizing workers. Looking at the call graph of my project, I think `vpn_rotator.py` could've probably been merged with `rotation_coordinator.py`. `vpn_runner.py` is the high level point that gets called by other things.

`src/hc_analysis.py` was my entry point to this project. It contains some analyses on understanding it all. For example, I looked at the IP distribution.

`src/http_client.py` is what it says, not much to add.

`src/jobpageref_cli.py` The entry point for scraping URLs refering to actual vacancies.
`src/jobpage_cli.py` the entry point for scraping actual vacancies. This code was inspired a lot by `src/jobpageref_cli.py`

`src/jobpageref_engine.py` the actual engine behind the CLI tool.
`src/jobpage_engine.py` the actual engine behind the CLI tool. This code was inspired a lot by `src/jobpageref_engine.py`

`src/logging_utils.py` helps to write to `stdout` while also saving it as a log file.

`src/subdomain_enum.py` my nearly 100% vibe coded enum project. I started with DNSDumpster because I knew that service from back in the day and went on from there.

`src/xml_parser.py` is what it says.

`src/avature_jobs.db` shouldn't be in `src` but I didn't get around to moving it. It's the database were I put everything in. The schema is in `src/db/client.py`

`Agent.md` shows the instructions for the agent to use my call graph tool, it allows the agent to have an instant high level overview of my codebase.

`datalake` is a fancy name for "I dump data here and I don't care exactly what as long as it is relevant and related to this project". This folder was used a lot in conjunction with `src/hc_analysis.py`. Some imports might've been broken by now because at the time when I used this folder a lot, there was no `src`. There was only `hc_analysis.py`.

`example_logs` some example logs of what I'd get using the `jobpageref_cli.py` (1 and 2) and `jobpage_cli.py` (3).

`ipython_and_shell_snippets` ironically does not have shell snippets, but it was about to have them. This is all code when I was more or less done with scraping everything I wanted to scrape. This folder is me vibe coding and exploring what I've scraped. It resulted in `verify_vacancies10.py` which is the most insane way I've used to create a website. And you're talking to a former Smalltalk developer! It was fun to explore the data a bit. It was fun to build a word cloud feature that uniquely represents what that vacancy is about. This part was almost all fully vibe coded. There is almost no rhyme or reason in this folder, I created everything super quick. It all resulted into `verify_vacancies10.py`.

## Could I have found more vacancies?
Yes, but I felt that I was hitting the 24 hour mark. I will continue, but for the purposes of this challenge. This is my submission.

## Time spent
While I haven't tracked my time, I do have a general idea.

Here it is:
* 12 hours reverse engineering my favorite endpoint for getting the full catalog (I was stubborn that's why it's 12 hours).
* 6 hours for creating the code to obtain the job URLs while enumerating potential candidates.
* 12 hours for refactoring it so I could quite easily repeat the process for obtaining the actual vacancies, or extend it.
* 3 hours for creating the code to obtain the actual vacancies.
* A few hours for vibe coding a frontend to visualize the data and play with the data (I don't consider this part of the challenge but definitely made it fun! So I'll leave that in here)

## Why did I go above 24 hours?
I simply had fun. I didn't do it for you. I did it for myself. I find in programming there must be fun, hence I do challenges my way. Also, I felt challenged in all the right ways and was learning a lot. Many things that you see in this codebase were things I vaguely knew about. Now I know much more about them.

Also, if you look at the pure coding + refactoring part: that took 21 hours. Sometimes reverse engineering an API will take long, sometimes it'll be quick (I got a fun story on that one). It's not fully clear if each hour should be fully be accounted for this challenge.

## Reflections
I've learned a lot in this challenge. If I'd need to do something similar, I could set up something similar way quicker. It also shows me what areas I'd need to work on to be much better at this job. It was a lot of fun to dive a bit deeper into VPN internals other than "I have a VPN subscription". It was also fun to write multi-threaded code. While I've had to know how to implement my own locks and atomic operations, I've never needed to truly think about those things during my career. It's something I found a bit of a shame as I loved Maurice Herlihy's course on it.

Also feeling **the desperate need** to think about software architecture was refreshing. I'm a simple person, I write simple code. I only start to write more complex code when the situation requires me to. It was clear to me that the situation required me to think a bit on how to structure this project. Only one coding challenge (way back in the day) has done this.

It was fun, it was a great learning experience. I don't really mind too much what comes from this. This challenge has shown me that I'm fit for the job. I may or may not be the best candidate, but regardless, I'm fit for the job.

With that said, I would love to have a chat to discuss ideas! Not for job related purposed but just for the love of the game! I don't think you have my Zipf's law word cloud feature in hiring.cafe (I'm not sure if one should exactly want to but besides the point, haha).
