NAME := paper
FILES := broker.py records.py settings.py requirements.txt README.md Makefile forge.toml

.PHONY: run zip clean

run:
	python broker.py

zip: $(NAME).zip

$(NAME).zip: $(FILES)
	rm -f $@
	zip -q $@ $(FILES)

clean:
	rm -f $(NAME).zip
