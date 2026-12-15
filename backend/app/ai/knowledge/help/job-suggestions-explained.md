---
title: How job suggestions and fit work
summary: Fit bands, the "Why this?" explanation, the job-fit model and how to hide a suggestion.
---
## Fit bands
Suggestions show a fit band instead of a percentage: **Strong fit**, **Good fit**, **Partial fit** or **Low fit**. Bands avoid false precision: a score is a starting point, not a verdict, and every job is still listed in search.

## What "Why this?" shows
The explanation lists the factors that raised or lowered the fit, such as required skills you have, location, workplace preference, experience compared with the level, text similarity between your profile and the listing, and pay. It also lists matched and missing skills. These are the exact contributions the model used.

## The job-fit model
Fit comes from a logistic regression model trained with scikit-learn. Until enough real feedback exists, the model is trained on synthetic demo data, and suggestions say so. If no model is active, a simple rule-based score is used and labelled as such. Only job-relevant signals are used: nothing about who you are, such as age, gender, nationality or photo.

## Hiding a suggestion
Choose "Not for me" to hide a suggestion. It stays hidden for 90 days and the feedback helps future training. Saving or applying to a job also counts as positive feedback.

## Improving your suggestions
Add missing skills to your profile, keep your headline specific, and set your workplace and location preferences.
