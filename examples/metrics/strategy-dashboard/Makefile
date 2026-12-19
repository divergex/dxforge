NAME := strategy-dashboard
FILES := dashboard.py pnl.py test_pnl.py settings.py requirements.txt README.md Makefile forge.toml

.PHONY: run zip clean

run:
	streamlit run dashboard.py

zip: $(NAME).zip

$(NAME).zip: $(FILES)
	rm -f $@
	zip -q $@ $(FILES)

clean:
	rm -f $(NAME).zip
