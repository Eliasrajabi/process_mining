# data

Place the raw source file here by hand:

- `dtu_enriched_dansk.csv`: raw exam records from the group drive, one row per assessment (pseudonymised student
  number, programme, course code and name, grade, assessment date, plus course attributes). It is the pipeline's
  only data input.

This folder is never committed to git (the file is about 127 MB and holds student records), and its contents must not
be edited. Everything in this folder except this README is gitignored.
