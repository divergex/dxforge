NAME := yfinance-historical
FILES := feed.py requirements.txt README.md Makefile

.PHONY: run zip clean

run:
	python feed.py

zip: $(NAME).zip

$(NAME).zip: $(FILES)
	rm -f $@
	zip -q $@ $(FILES)

clean:
	rm -f $(NAME).zip
