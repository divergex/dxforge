NAME := sma-cross
FILES := strategy.py records.py settings.py requirements.txt README.md Makefile forge.toml

.PHONY: run zip clean

run:
	python strategy.py

zip: $(NAME).zip

$(NAME).zip: $(FILES)
	rm -f $@
	zip -q $@ $(FILES)

clean:
	rm -f $(NAME).zip
