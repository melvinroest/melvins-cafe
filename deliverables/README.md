This folder shows the final deliverable. If you want the vacancies then the plain_text column is filled with data. Note, not all rows have a filled plain_text column. If that is the case it means I only found the jobref/vacancy URL for it but not the actual content. This can be because of a few reasons. One of the biggest reason is that I've scraped for maximally 24 hours.

Another final deliverable is the prototyped website itself where you can see it in action, but I'll give that via a Google Drive link as it is +150 MB. All the vacancies that are on the prototyped site have an application URL whereas this data also has vacancies where I could not find an application URL.

Q&A:
### How many entries are in this file?

```python
In [24]: len(df)
Out[24]: 33337
```

### So how much are just job references and did not attempt to scrape the actual vacancy?
```python
In [9]: len(df.filter(pl.col('status_code_at_fetch').is_null() & pl.col('plain_text').is_null()))
Out[9]: 14336
```

### How many vacancies did I successfully scrape in total?
```python
In [13]: len(df.filter(pl.col('plain_text').is_not_null()))
Out[13]: 15841
```

### How many vacancies did I try to scrape but it didn't work out?
```python
In [23]: len(df.filter(pl.col('status_code_at_fetch') == '202'))
Out[23]: 3160
```

### How many vacancies did I fully scrape such that it also includes an application URL?
```python
In [26]: len(df.filter(pl.col('plain_text').is_not_null() & pl.col('applicationmethods_href').is_not_null()))
Out[26]: 8653
```

Yep! That's the amount of vacancies that I see on my prototyped website, 8653!
