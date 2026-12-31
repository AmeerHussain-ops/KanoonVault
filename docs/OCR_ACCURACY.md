# OCR accuracy

Measured on 31 December 2026 with PaddleOCR 2.9.1 on a PC without a GPU. Vision OCR and Tesseract were not used.

## Printed English

Ten made-up legal pages: clean, low resolution, blurred, tilted, shadowed, faded, speckled, and turned by 90, 180 and 270 degrees. "Facts" are numbers, dates, amounts and the words "not", "no" and "refused".

| | Before | Now |
|---|---|---|
| Wrong characters | 26.7% | 1.5% |
| Wrong characters, straight pages only (7) | 6.7% | 2.0% |
| Facts missed | 13 of 144 | 6 of 144 |

This is a small, made-up set. It was used to choose the settings, so expect worse results on real scans.

## Urdu and handwriting

**Not read.** On seven real photos of Urdu documents, 6 of 53 numbers were found (9 before) and no usable Urdu text. All seven now show "MOST OF THIS PAGE WAS NOT READ". Before, there was no warning, and 27 of the 36 numbers stored were wrong. Now 12 are stored and 6 of them are wrong, so don't rely on anything read from such a page.

## Known limits

- An amount can be misread without a warning, for example a comma read as a point in a low-resolution scan. Check every amount and date against the original.
- Blurred pages can lose the spaces between words, which makes those words harder to search for.
- Reading took 8 to 23 seconds for a page of about 1240x1000 pixels while other programs were running, and longer for photos. Smaller pages on an idle PC took 2 to 9 seconds.
- A TIFF can have at most 100 pages, and an image at most 60 million pixels a page. Larger pictures inside a PDF are not read, and you are warned.
- The size limit does not cover pictures written directly into a PDF page's drawing commands (inline images). They are rare and usually small.
- Text hidden on a page without a picture, such as text under a white box or in near-white, gives no warning.
- When the text attached to a scan is kept, search looks only at that text. The words in the picture are in the warning, but searching for them does not find the page.
- Timeline labels such as "Arrest" are found by simple rules. Unusual wording can still get a wrong label, so read the sentence shown next to it. Events in a sentence that says disputed, alleged, denied or whether are marked "Check".
- The app keeps working while it reads, and reads one scan or PDF at a time.

## Choices made by measurement

- Greyscale, enlarged to at least 1,500 pixels wide, contrast stretched: best of six preparations tried.
- PaddleOCR's default detection size (960). A size of 1,600 missed twice as many facts.
- Lines below 0.5 confidence are left out and listed in a warning.
