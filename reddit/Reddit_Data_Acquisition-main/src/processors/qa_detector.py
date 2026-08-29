import html
import re
import math
from typing import List, Dict, Any, Set
from src.models.reddit import QAPair
from src.logger import get_logger

logger = get_logger(__name__)

ENGLISH_STOPWORDS = {
    'a', 'about', 'above', 'after', 'again', 'against', 'all', 'am', 'an', 'and',
    'any', 'are', 'aren', 'as', 'at', 'be', 'because', 'been', 'before', 'being',
    'below', 'between', 'both', 'but', 'by', 'can', 'could', 'did', 'didn', 'do',
    'does', 'doesn', 'doing', 'don', 'down', 'during', 'each', 'few', 'for', 'from',
    'further', 'had', 'hadn', 'has', 'hasn', 'have', 'haven', 'having', 'he', 'her',
    'here', 'hers', 'herself', 'him', 'himself', 'his', 'how', 'i', 'if', 'in',
    'into', 'is', 'isn', 'it', 'its', 'itself', 'just', 'me', 'more', 'most', 'my',
    'myself', 'no', 'nor', 'not', 'now', 'of', 'off', 'on', 'once', 'only', 'or',
    'other', 'our', 'ours', 'ourselves', 'out', 'over', 'own', 'same', 'she', 'should',
    'so', 'some', 'such', 'than', 'that', 'the', 'their', 'theirs', 'them', 'themselves',
    'then', 'there', 'these', 'they', 'this', 'those', 'through', 'to', 'too',
    'under', 'until', 'up', 'very', 'was', 'wasn', 'we', 'were', 'weren', 'what',
    'when', 'where', 'which', 'while', 'who', 'whom', 'why', 'with', 'would',
    'you', 'your', 'yours', 'yourself', 'yourselves'
}


def is_valid_comment_text(text: str) -> bool:
    """Check if comment body is valid and not a deletion/removal placeholder."""
    if not text:
        return False
    clean = html.unescape(str(text)).strip().lower()
    if not clean or clean in ('[deleted]', '[removed]', '[ removed by reddit ]'):
        return False
    if clean.startswith('[deleted') or clean.startswith('[removed'):
        return False
    return True


class QADetector:
    """Detects Question-Answer pairs from comments using structural and relevance heuristics."""

    THRESHOLD_DIRECT = 0.15      # Minimum relevance score required for direct_reply match
    THRESHOLD_SIBLING = 0.25     # Minimum relevance score required for thread_sibling match
    THRESHOLD_FALLBACK = 0.35    # Strict minimum relevance score required for fallback_top_score match

    @staticmethod
    def is_question(comment_or_text: Any) -> bool:
        """
        Determines if a comment is primarily a genuine question.

        Heuristics applied:
        1. Decodes HTML entities (e.g., &#39; -> ').
        2. Requires a question mark '?' to be present.
        3. Rejects long comments (>60 words or >350 chars) containing embedded questions.
        4. Accepts text ending with '?' (ignoring trailing quotes, parens, brackets).
        5. Accepts text where '?' is near the end (allowing short sign-offs like 'Thanks').
        """
        if isinstance(comment_or_text, dict):
            text = comment_or_text.get('body', '')
        elif hasattr(comment_or_text, 'body'):
            text = getattr(comment_or_text, 'body', '')
        elif isinstance(comment_or_text, str):
            text = comment_or_text
        else:
            text = str(comment_or_text) if comment_or_text else ''

        if not is_valid_comment_text(text):
            return False

        text = html.unescape(text).strip()

        if '?' not in text:
            return False

        words = text.split()
        word_count = len(words)
        char_count = len(text)

        if word_count > 60 or char_count > 350:
            return False

        cleaned_end = text.rstrip(' "\')}]')
        if cleaned_end.endswith('?'):
            return True

        qmark_pos = text.rfind('?')
        trailing_chars = len(text) - (qmark_pos + 1)
        if trailing_chars <= 25:
            return True

        return False

    @staticmethod
    def _get_meaningful_words(text: str) -> Set[str]:
        """Strips HTML, punctuation, and English stopwords to return meaningful normalized terms."""
        if not text:
            return set()
        clean = html.unescape(text).lower()
        raw_tokens = re.findall(r'\b[a-z0-9]+(?:\'[a-z]+)?\b', clean)
        meaningful = set()
        for tok in raw_tokens:
            if tok in ENGLISH_STOPWORDS:
                continue
            if len(tok) >= 3 or (len(tok) >= 2 and any(c.isdigit() for c in tok)):
                stemmed = tok
                if len(tok) > 4 and tok.endswith('s') and not tok.endswith('ss'):
                    stemmed = tok[:-1]
                meaningful.add(stemmed)
        return meaningful

    @staticmethod
    def _is_valid_answer_candidate(candidate: Dict[str, Any]) -> bool:
        """Verifies candidate is non-empty, not deleted/removed, and not itself a question."""
        body = candidate.get('body', '')
        if not is_valid_comment_text(body):
            return False
        if QADetector.is_question(candidate):
            return False
        words = body.split()
        if len(words) == 0:
            return False
        return True

    @staticmethod
    def _calculate_text_relevance(question_text: str, answer_text: str) -> float:
        """
        Calculates a rule-based relevance score between 0.0 and 1.0 based on:
        1. Meaningful content word & topic overlap (Jaccard / Cosine-like keyword overlap)
        2. Important entity, proper noun & numerical term matching
        3. Structural answer responsiveness (applied ONLY if topical connection exists)
        """
        q_clean = html.unescape(question_text).strip()
        a_clean = html.unescape(answer_text).strip()

        q_words = QADetector._get_meaningful_words(q_clean)
        a_words = QADetector._get_meaningful_words(a_clean)

        if not a_words or not q_words:
            return 0.0

        # 1. Content Keyword Overlap Score
        intersection = q_words & a_words
        overlap_q = len(intersection) / len(q_words)
        jaccard = len(intersection) / len(q_words | a_words)
        cosine_like = len(intersection) / (math.sqrt(len(q_words) * len(a_words)))

        keyword_score = max(jaccard, cosine_like, overlap_q * 0.75)

        # 2. Entity & Number Matching
        q_numbers = set(re.findall(r'\b\d+(?:\.\d+)?\b', q_clean))
        a_numbers = set(re.findall(r'\b\d+(?:\.\d+)?\b', a_clean))
        number_match = len(q_numbers & a_numbers) > 0 if q_numbers else False

        q_caps = set(re.findall(r'\b[A-Z][a-zA-Z0-9]+\b', q_clean))
        a_caps = set(re.findall(r'\b[A-Z][a-zA-Z0-9]+\b', a_clean))
        q_entities = {c.lower() for c in q_caps if c.lower() not in ENGLISH_STOPWORDS}
        a_entities = {c.lower() for c in a_caps if c.lower() not in ENGLISH_STOPWORDS}
        entity_match = len(q_entities & a_entities) > 0 if q_entities else False

        # Substring/stem topic containment
        q_long_words = {w for w in q_words if len(w) >= 4}
        a_lower = a_clean.lower()
        topic_contained = any(qw in a_lower for qw in q_long_words)

        has_topical_link = (len(intersection) > 0) or number_match or entity_match or topic_contained

        # 3. Answer Responsiveness Bonus (APPLIED ONLY WHEN A TOPICAL LINK EXISTS)
        responsiveness_bonus = 0.0
        q_lower = q_clean.lower()

        if has_topical_link:
            if q_lower.startswith(('why', 'how come')):
                if any(marker in a_lower for marker in ('because', 'due to', 'since', 'reason', 'so that', 'means that', 'results in')):
                    responsiveness_bonus += 0.10
            elif q_lower.startswith(('how ', 'how do', 'how can', 'how to')):
                if any(marker in a_lower for marker in ('by ', 'using ', 'with ', 'through ', 'you can ', 'first ')):
                    responsiveness_bonus += 0.10
            elif q_lower.startswith(('is ', 'are ', 'did ', 'do ', 'does ', 'was ', 'were ', 'can ', 'could ', 'would ')):
                if any(a_lower.startswith(w) for w in ('yes', 'no', 'yeah', 'yep', 'nope', 'nah', 'not ', 'actually')):
                    responsiveness_bonus += 0.10

            if number_match:
                responsiveness_bonus += 0.10
            if entity_match:
                responsiveness_bonus += 0.10

        total_score = (keyword_score * 0.70) + responsiveness_bonus

        # Strict Penalty: If NO topical link at all, score is 0.0
        if not has_topical_link:
            total_score = 0.0

        return min(1.0, max(0.0, total_score))

    @staticmethod
    def _score_candidate(question_c: Dict[str, Any], candidate_c: Dict[str, Any]) -> float:
        """
        Scores a candidate for a given question.
        Relevance is primary (0.0 to 1.0).
        Comment score acts purely as a secondary tie-breaker (never overrides relevance).
        """
        q_text = question_c.get('body', '')
        a_text = candidate_c.get('body', '')

        relevance = QADetector._calculate_text_relevance(q_text, a_text)
        c_score = candidate_c.get('score', 0)
        tie_breaker = min(max(c_score, 0), 500) * 0.0001

        return relevance + tie_breaker

    @staticmethod
    def extract_qa_pairs(post_id: str, comment_tree_or_list: List[Dict[str, Any]] or List[Any]) -> List[QAPair]:
        qa_pairs = []

        comments_flat = []
        def flatten(nodes):
            for node in nodes:
                item = node.to_dict() if hasattr(node, 'to_dict') else node
                comments_flat.append(item)
                if isinstance(item, dict) and 'replies' in item:
                    flatten(item['replies'])
        flatten(comment_tree_or_list)

        comments_sorted = sorted(
            [c for c in comments_flat if is_valid_comment_text(c.get('body', ''))],
            key=lambda x: x.get('score', 0),
            reverse=True
        )

        question_comments = [c for c in comments_sorted if QADetector.is_question(c)]
        used_answer_ids = set()

        for question_c in question_comments:
            q_id = question_c.get('comment_id')
            q_parent = question_c.get('parent_id')

            # Priority 1: Direct replies (parent_id == question.comment_id)
            direct_candidates = [
                c for c in comments_sorted
                if c.get('parent_id') == q_id
                and c.get('comment_id') not in used_answer_ids
                and QADetector._is_valid_answer_candidate(c)
            ]

            # Priority 2: Thread Sibling replies (parent_id == question.parent_id)
            sibling_candidates = [
                c for c in comments_sorted
                if c.get('parent_id') == q_parent
                and c.get('comment_id') != q_id
                and c.get('comment_id') not in used_answer_ids
                and QADetector._is_valid_answer_candidate(c)
            ] if q_parent and q_parent != post_id else []

            # Priority 3: Fallback candidates in the same post
            fallback_candidates = [
                c for c in comments_sorted
                if c.get('comment_id') != q_id
                and c.get('comment_id') not in used_answer_ids
                and QADetector._is_valid_answer_candidate(c)
            ]

            best_answer = None
            match_type = "unverified"
            verification_status = "unverified_best_effort"
            confidence_score = 0.5

            # Priority 1: Select best Direct Reply (must pass THRESHOLD_DIRECT relevance)
            if direct_candidates:
                valid_directs = []
                for c in direct_candidates:
                    rel = QADetector._calculate_text_relevance(question_c.get('body', ''), c.get('body', ''))
                    if rel >= QADetector.THRESHOLD_DIRECT:
                        score = QADetector._score_candidate(question_c, c)
                        valid_directs.append((c, score))

                if valid_directs:
                    valid_directs.sort(key=lambda x: x[1], reverse=True)
                    best_answer = valid_directs[0][0]
                    match_type = "direct_reply"
                    verification_status = "verified_direct_reply"
                    confidence_score = 0.95

            # Priority 2: Select best Thread Sibling (if no relevant direct reply passed threshold)
            if not best_answer and sibling_candidates:
                valid_siblings = []
                for c in sibling_candidates:
                    rel = QADetector._calculate_text_relevance(question_c.get('body', ''), c.get('body', ''))
                    if rel >= QADetector.THRESHOLD_SIBLING:
                        score = QADetector._score_candidate(question_c, c)
                        valid_siblings.append((c, score))

                if valid_siblings:
                    valid_siblings.sort(key=lambda x: x[1], reverse=True)
                    best_answer = valid_siblings[0][0]
                    match_type = "thread_sibling"
                    verification_status = "unverified_thread_sibling"
                    confidence_score = 0.70

            # Priority 3: Select best Fallback candidate (if no relevant direct reply and no relevant sibling passed threshold)
            if not best_answer and fallback_candidates:
                valid_fallbacks = []
                for c in fallback_candidates:
                    rel = QADetector._calculate_text_relevance(question_c.get('body', ''), c.get('body', ''))
                    if rel >= QADetector.THRESHOLD_FALLBACK:
                        score = QADetector._score_candidate(question_c, c)
                        valid_fallbacks.append((c, score))

                if valid_fallbacks:
                    valid_fallbacks.sort(key=lambda x: x[1], reverse=True)
                    best_answer = valid_fallbacks[0][0]
                    match_type = "fallback_top_score"
                    verification_status = "unverified_fallback"
                    confidence_score = 0.40

            if best_answer:
                used_answer_ids.add(best_answer.get('comment_id'))

                question_text = html.unescape(question_c.get('body', '')).strip()
                answer_text = html.unescape(best_answer.get('body', '')).strip()
                score_sig = question_c.get('score', 0) + best_answer.get('score', 0)

                qa_pairs.append(QAPair(
                    post_id=post_id,
                    question_comment_id=q_id,
                    answer_comment_id=best_answer.get('comment_id'),
                    question=question_text,
                    answer=answer_text,
                    score_signal=score_sig,
                    match_type=match_type,
                    verification_status=verification_status,
                    confidence_score=confidence_score
                ))

        logger.info(f"Detected {len(qa_pairs)} valid Q&A pairs in post {post_id}.")
        return qa_pairs
