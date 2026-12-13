from stream_producer.comment_request import CustomerReviewEvent
from stream_producer.config import settings
from stream_producer.producer import kafka_producer


class ReviewService:

    @staticmethod
    def publish_review(review: CustomerReviewEvent):

        kafka_producer.send(
            topic=settings.KAFKA_TOPIC_REVIEWS,
            key=review.customer_id,
            value=review.model_dump(mode="json"),
        )
