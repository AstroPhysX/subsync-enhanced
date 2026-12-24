#include "speechrec.h"
#include "text/utf8.h"
#include "general/exception.h"
#include "general/logger.h"
#include <chrono>
#include <cstring>
#include <cstdint>

using namespace std;


SpeechRecognition::SpeechRecognition() :
	m_ps(NULL),
	m_config(NULL),
	m_utteranceStarted(false),
	m_discardPendingWords(false),
	m_framePeriod(0.0),
	m_deltaTime(-1.0),
	m_timeBase(0.0),
	m_minProb(1.0f),
	m_minLen(0)
{
	m_config = cmd_ln_parse_r(NULL, ps_args(), 0, NULL, TRUE);
	if (m_config == NULL)
		throw EXCEPTION("can't init Sphinx configuration")
			.module("SpeechRecognition", "cmd_ln_parse_r");
}

SpeechRecognition::~SpeechRecognition()
{
	cmd_ln_free_r(m_config);
}

void SpeechRecognition::discardPendingWords()
{
	// Called by the controller; only the extractor thread touches m_ps.
	m_discardPendingWords.store(true);
}

void SpeechRecognition::setParam(const string &key, const string &val)
{
	arg_t const *args = ps_args();

	for (size_t i = 0; args[i].name != NULL; i++)
	{
		if (key == args[i].name)
		{
			int type = args[i].type;
			if (type & ARG_INTEGER)
				cmd_ln_set_int_r(m_config, key.c_str(), atol(val.c_str()));
			else if (type & ARG_FLOATING)
				cmd_ln_set_float_r(m_config, key.c_str(), atof(val.c_str()));
			else if (type & ARG_STRING)
				cmd_ln_set_str_r(m_config, key.c_str(), val.c_str());
			else if (type & ARG_BOOLEAN)
				cmd_ln_set_boolean_r(m_config, key.c_str(),
						!(val.empty() || val == "0"));
			else
				throw EXCEPTION("invalid parameter type")
					.module("SpeechRecognition", "setParameter")
					.add("parameter", key)
					.add("value", val)
					.add("type", type);

			return;
		}
	}

	throw EXCEPTION("parameter not supported")
		.module("SpeechRecognition", "setParameter")
		.add("parameter", key)
		.add("value", val);
}

void SpeechRecognition::addWordsListener(WordsListener listener)
{
	m_wordsNotifier.addListener(listener);
}

bool SpeechRecognition::removeWordsListener(WordsListener listener)
{
	return m_wordsNotifier.removeListener(listener);
}

void SpeechRecognition::setMinWordProb(float minProb)
{
	m_minProb = minProb;
}

void SpeechRecognition::setMinWordLen(unsigned minLen)
{
	m_minLen = minLen;
}

void SpeechRecognition::start(const AVStream *stream)
{
	if ((m_ps = ps_init(m_config)) == NULL)
		throw EXCEPTION("can't init Sphinx engine")
			.module("SpeechRecognition", "ps_init");

	int32_t frate = cmd_ln_int32_r(m_config, "-frate");
	m_framePeriod = 1.0 / (double)frate;

	if (frate == 0)
		throw EXCEPTION("can't get frame rate value")
			.module("SpeechRecognition", "cmd_ln_int32_r");

	if (ps_start_utt(m_ps))
		throw EXCEPTION("can't start speech recognition")
			.module("SpeechRecognition", "ps_start_utt");

	m_utteranceStarted = false;
	m_timeBase = av_q2d(stream->time_base);
}

void SpeechRecognition::stop()
{
	if (m_ps)
	{
		const auto begin = chrono::steady_clock::now();
		if (ps_end_utt(m_ps))
			throw EXCEPTION("can't stop speech recognition")
				.module("SpeechRecognition", "ps_end_utt");
		const auto ended = chrono::steady_clock::now();

		if (m_utteranceStarted)
		{
			parseUtterance();
			m_utteranceStarted = false;
		}
		const auto parsed = chrono::steady_clock::now();

		ps_free(m_ps);
		m_ps = NULL;
		const auto freed = chrono::steady_clock::now();
		logger::debug("cleanup", "speech stop: end utterance %.3fs, parse %.3fs, free %.3fs",
				chrono::duration<double>(ended - begin).count(),
				chrono::duration<double>(parsed - ended).count(),
				chrono::duration<double>(freed - parsed).count());
	}
}

void SpeechRecognition::feed(const AVFrame *frame)
{
	if (m_deltaTime < 0.0)
		m_deltaTime = m_timeBase * frame->pts;

	const int16 *data = (const int16*) frame->data[0];
	size_t size = frame->nb_samples;

	const auto processBegin = chrono::steady_clock::now();
	int no = ps_process_raw(m_ps, data, size, FALSE, FALSE);
	const double processSeconds = chrono::duration<double>(
			chrono::steady_clock::now() - processBegin).count();
	if (processSeconds >= 0.5)
		logger::debug("cleanup", "speech feed: slow ps_process_raw %.3fs (%zu samples)",
				processSeconds, size);
	if (no < 0)
		throw EXCEPTION("speech recognition error")
			.module("SpeechRecognition", "ps_process_raw");

	uint8 inSpeech = ps_get_in_speech(m_ps);
	if (inSpeech && !m_utteranceStarted)
	{
		m_utteranceStarted = true;
	}
	if (!inSpeech && m_utteranceStarted)
	{
		const auto endBegin = chrono::steady_clock::now();
		if (ps_end_utt(m_ps))
			throw EXCEPTION("can't end utterance")
				.module("SpeechRecognition", "ps_end_utt");
		const auto ended = chrono::steady_clock::now();

		parseUtterance();
		const auto parsed = chrono::steady_clock::now();

		if (ps_start_utt(m_ps))
			throw EXCEPTION("can't start utterance")
				.module("SpeechRecognition", "ps_start_utt");
		const auto started = chrono::steady_clock::now();
		const double endSeconds = chrono::duration<double>(ended - endBegin).count();
		const double parseSeconds = chrono::duration<double>(parsed - ended).count();
		const double startSeconds = chrono::duration<double>(started - parsed).count();
		if (endSeconds + parseSeconds + startSeconds >= 0.5)
			logger::debug("cleanup", "speech feed: slow utterance end %.3fs, parse/notify %.3fs, restart %.3fs",
					endSeconds, parseSeconds, startSeconds);

		m_utteranceStarted = false;
	}
}

void SpeechRecognition::flush()
{
}

void SpeechRecognition::discontinuity()
{
	if (ps_end_utt(m_ps))
		throw EXCEPTION("can't stop speech recognition")
			.module("SpeechRecognition", "ps_end_utt");

	if (m_utteranceStarted)
		parseUtterance();

	m_deltaTime = -1.0;
	if (ps_start_stream(m_ps))
	{
		throw EXCEPTION("can't reset speech recognition engine")
			.module("SpeechRecognition", "sphinx", "ps_start_stream");
	}

	if (ps_start_utt(m_ps))
		throw EXCEPTION("can't start speech recognition")
			.module("SpeechRecognition", "ps_start_utt");

	m_utteranceStarted = false;
}

void SpeechRecognition::parseUtterance()
{
	// ps_seg_iter can itself compute a costly lattice/best path. Do not
	// request it for a task whose result has already been saved.
	if (m_discardPendingWords.load())
	{
		logger::debug("cleanup", "speech cleanup: discarded pending word parsing");
		return;
	}

	for (ps_seg_t *it=ps_seg_iter(m_ps); it!=NULL; it=ps_seg_next(it))
	{
		// The stop request can also arrive while ps_seg_iter/ps_seg_next or
		// a listener is running. Free the live iterator on early exit.
		if (m_discardPendingWords.load())
		{
			ps_seg_free(it);
			logger::debug("cleanup", "speech cleanup: discarded remaining word parsing");
			return;
		}

		const char *text = ps_seg_word(it);
		if (text && text[0] != '<' && text[0] != '[')
		{
			string word = text;
			if ((word.size() > 3) && (word.back() == ')'))
			{
				size_t pos = word.size() - 2;
				while (word[pos] >= '0' && word[pos] <= '9' && pos > 0)
					pos--;

				if (pos <= word.size()-3 && word[pos] == '(')
					word.resize(pos);
			}

			int begin, end;
			ps_seg_frames(it, &begin, &end);
			const double time = ((double)begin+(double)end) * m_framePeriod / 2.0;

			const int pprob = ps_seg_prob(it, NULL, NULL, NULL);
			const float prob = logmath_exp(ps_get_logmath(m_ps), pprob);

			if (Utf8::size(word) >= m_minLen && prob >= m_minProb
					&& !m_discardPendingWords.load())
				m_wordsNotifier.notify(Word(word, time + m_deltaTime, 0.0f, prob));
		}
	}
}

